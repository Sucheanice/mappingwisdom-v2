import json
import asyncio
import logging
import re
from typing import AsyncGenerator
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import func

from openai import OpenAI

from app.config import settings
from app.database import SessionLocal
from app.models import Personnel, LocationReport, WeatherAlert, EarthquakeEvent
from app.services.weather import get_weather
from app.services.ai_insights import enrich

logger = logging.getLogger(__name__)

ROUTER_SYSTEM_PROMPT = """你是气象安全路由助手。根据用户输入返回JSON，不输出其他文字。

分类规则：
- 打招呼/问功能 → intent=chat, reply=简短回复
- 查人员位置/分布/列表/统计 → intent=function_call, function=对应函数
- 查天气/告警/预报 → intent=function_call, function=对应函数
- 风险分析/安全评估 → intent=function_call
- 其他无关问题 → intent=deny, reply="抱歉，我是气象安全助手，仅能回答野外作业安全相关问题。"

函数列表：
query_personnel_locations: 查人员位置, params: {name: "姓名"(可选)}
query_weather_current: 查天气, params: {city: "城市"}或{personnel_name: "姓名"}
query_weather_alerts: 查告警, params: {hours: 24}
query_personnel_list: 人员列表, params: {}
query_location_stats: 人员分布, params: {}
analyze_risk: 风险分析, params: {target: "城市或姓名"}
query_earthquake_recent: 查最近地震, params: {limit: 10, min_magnitude: 2.0}

示例：
用户:你好 → {"intent":"chat","reply":"你好，有什么可以帮你？"}
用户:张伟在哪 → {"intent":"function_call","function":"query_personnel_locations","params":{"name":"张伟"}}
用户:天气怎么样 → {"intent":"function_call","function":"query_weather_current","params":{}}
用户:最近地震 → {"intent":"function_call","function":"query_earthquake_recent","params":{"limit":10}}
用户:写代码 → {"intent":"deny","reply":"抱歉，我是气象安全助手，仅能回答野外作业安全相关问题。"}"""

CHAT_SYSTEM_PROMPT = """你是气象安全智能助手，为野外作业管理人员提供服务。

回答规则：
1. 系统已为你准备好分析摘要，摘要基于真实数据预计算生成，可靠可信
2. 根据摘要内容自然组织语言回答用户，不要编造摘要中没有的数据
3. 回复自然、简洁，中文回答，120字以内
4. 涉及安全建议时要明确、可操作，引用摘要中的具体数据

{context}"""


def _query_personnel_locations(name: str | None = None) -> dict:
    db: Session = SessionLocal()
    try:
        q = db.query(Personnel)
        if name:
            q = q.filter(Personnel.name.like(f"%{name}%"))
        personnel_list = q.all()

        if not personnel_list:
            return {"personnel": [], "total": 0}

        pids = [p.id for p in personnel_list]
        subq = (
            db.query(
                LocationReport.personnel_id,
                func.max(LocationReport.created_at).label("max_time"),
            )
            .filter(LocationReport.personnel_id.in_(pids))
            .group_by(LocationReport.personnel_id)
            .subquery()
        )
        latest_reports = {
            r.personnel_id: r
            for r in db.query(LocationReport)
            .join(subq, (LocationReport.personnel_id == subq.c.personnel_id) & (LocationReport.created_at == subq.c.max_time))
            .all()
        }

        result = []
        for p in personnel_list:
            latest = latest_reports.get(p.id)
            item = {
                "name": p.name,
                "phone": p.phone,
                "has_location": latest is not None,
            }
            if latest:
                item["city"] = latest.city
                item["address"] = latest.address
                item["latitude"] = latest.latitude
                item["longitude"] = latest.longitude
                item["report_time"] = latest.created_at.strftime("%Y-%m-%d %H:%M")
                if latest.weather_info:
                    item["weather"] = {k: v for k, v in latest.weather_info.items() if k in ("weather", "temperature", "humidity", "winddirection")}
            result.append(item)

        return {"personnel": result, "total": len(result)}
    finally:
        db.close()


def _query_weather_alerts(hours: int = 24) -> dict:
    db: Session = SessionLocal()
    try:
        since = datetime.now() - timedelta(hours=hours)
        alerts = (
            db.query(WeatherAlert)
            .order_by(WeatherAlert.created_at.desc())
            .filter(WeatherAlert.created_at >= since)
            .limit(50)
            .all()
        )
        result = [
            {
                "id": a.id,
                "personnel_id": a.personnel_id,
                "level": a.level,
                "message": a.message,
                "temperature_change": a.temperature_change,
                "sent_sms": a.sent_sms,
                "created_at": a.created_at.strftime("%Y-%m-%d %H:%M"),
            }
            for a in alerts
        ]
        return {"alerts": result, "total": len(result), "hours": hours}
    finally:
        db.close()


def _query_personnel_list() -> dict:
    db: Session = SessionLocal()
    try:
        personnel = db.query(Personnel).order_by(Personnel.id).all()
        return {
            "personnel": [{"id": p.id, "name": p.name, "phone": p.phone} for p in personnel],
            "total": len(personnel),
        }
    finally:
        db.close()


def _query_location_stats() -> dict:
    db: Session = SessionLocal()
    try:
        subq = (
            db.query(
                LocationReport.personnel_id,
                func.max(LocationReport.created_at).label("max_time"),
            )
            .group_by(LocationReport.personnel_id)
            .subquery()
        )
        latest_reports = (
            db.query(LocationReport, Personnel.name)
            .join(Personnel, LocationReport.personnel_id == Personnel.id)
            .join(
                subq,
                (LocationReport.personnel_id == subq.c.personnel_id)
                & (LocationReport.created_at == subq.c.max_time),
            )
            .all()
        )

        cities: dict[str, list[str]] = {}
        for report, name in latest_reports:
            city = report.city or "未知"
            if city not in cities:
                cities[city] = []
            cities[city].append(name)

        stats = [
            {"city": city, "count": len(names), "personnel": names}
            for city, names in sorted(cities.items(), key=lambda x: -len(x[1]))
        ]

        return {"regions": stats, "total_regions": len(stats), "total_personnel": sum(s["count"] for s in stats)}
    finally:
        db.close()


async def _query_weather_current(city: str | None = None, personnel_name: str | None = None) -> dict:
    db: Session = SessionLocal()
    try:
        target_city = city
        if personnel_name and not target_city:
            p = db.query(Personnel).filter(Personnel.name.like(f"%{personnel_name}%")).first()
            if p:
                latest = (
                    db.query(LocationReport)
                    .filter(LocationReport.personnel_id == p.id)
                    .order_by(LocationReport.created_at.desc())
                    .first()
                )
                if latest and latest.city:
                    target_city = latest.city

        if target_city:
            weather = await get_weather(target_city)
            return {"city": target_city, "weather": weather}
        return {"city": "未知", "weather": None}
    finally:
        db.close()


async def _analyze_risk(target: str) -> dict:
    db: Session = SessionLocal()
    try:
        personnel = db.query(Personnel).filter(
            (Personnel.name.like(f"%{target}%")) | (Personnel.phone.like(f"%{target}%"))
        ).all()

        if not personnel:
            locations_data = [{"city": target, "personnel": "未知"}]
        else:
            locations_data = []
            for p in personnel:
                latest = (
                    db.query(LocationReport)
                    .filter(LocationReport.personnel_id == p.id)
                    .order_by(LocationReport.created_at.desc())
                    .first()
                )
                city = latest.city if latest else "未知"
                locations_data.append({"city": city, "personnel": p.name})

        risk_info = {"target": target, "locations": locations_data}

        city_weather_tasks = [
            get_weather(loc["city"]) if loc["city"] != "未知" else None
            for loc in locations_data
        ]
        weathers = await asyncio.gather(*[t for t in city_weather_tasks if t], return_exceptions=True)
        wi = 0
        for i, loc in enumerate(locations_data):
            if loc["city"] != "未知":
                w = weathers[wi]
                if not isinstance(w, Exception):
                    loc["weather"] = w
                wi += 1

        alerts = (
            db.query(WeatherAlert)
            .order_by(WeatherAlert.created_at.desc())
            .limit(10)
            .all()
        )
        risk_info["recent_alerts"] = len([a for a in alerts if a.level in ("severe", "extreme")])

        extreme_weathers = [loc for loc in locations_data if loc.get("weather") and any(
            kw in str(loc["weather"].get("weather", "")) for kw in ["雨", "暴", "雪", "沙", "风"]
        )]
        risk_info["risk_indicators"] = {
            "extreme_weather_count": len(extreme_weathers),
            "recent_alert_count": risk_info["recent_alerts"],
            "personnel_count": len(personnel) if personnel else 1,
        }

        return risk_info
    finally:
        db.close()


def _query_earthquake_recent(limit: int = 10, min_magnitude: float = 0) -> dict:
    db: Session = SessionLocal()
    try:
        q = db.query(EarthquakeEvent).order_by(EarthquakeEvent.origin_time.desc())
        if min_magnitude > 0:
            q = q.filter(EarthquakeEvent.magnitude >= min_magnitude)
        events = q.limit(limit).all()
        result = [
            {
                "id": e.id,
                "magnitude": e.magnitude,
                "hypo_center": e.hypo_center,
                "depth": e.depth,
                "latitude": e.latitude,
                "longitude": e.longitude,
                "origin_time": e.origin_time.strftime("%Y-%m-%d %H:%M") if e.origin_time else "",
            }
            for e in events
        ]
        return {"earthquakes": result, "total": len(result)}
    finally:
        db.close()


FUNCTION_HANDLERS = {
    "query_personnel_locations": lambda **kw: _query_personnel_locations(kw.get("name")),
    "query_weather_alerts": lambda **kw: _query_weather_alerts(int(kw.get("hours", 24))),
    "query_personnel_list": lambda **kw: _query_personnel_list(),
    "query_location_stats": lambda **kw: _query_location_stats(),
    "query_earthquake_recent": lambda **kw: _query_earthquake_recent(
        int(kw.get("limit", 10)), float(kw.get("min_magnitude", 0))),
}


async def _execute_async_function(func_name: str, params: dict) -> dict:
    if func_name in ("query_weather_current", "analyze_risk"):
        if func_name == "query_weather_current":
            return await _query_weather_current(city=params.get("city"), personnel_name=params.get("personnel_name"))
        elif func_name == "analyze_risk":
            return await _analyze_risk(params.get("target", ""))
    handler = FUNCTION_HANDLERS.get(func_name)
    if handler:
        return handler(**params)
    return {"error": f"未知函数: {func_name}"}


def _parse_llm_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*\n?", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n?```\s*$", "", text, flags=re.MULTILINE)
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start_idx = text.find("{")
        if start_idx == -1:
            return {"intent": "chat", "reply": "抱歉，处理请求时出现错误，请重试。"}
        depth = 0
        for i in range(start_idx, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start_idx:i + 1])
                    except json.JSONDecodeError:
                        break
        return {"intent": "chat", "reply": "抱歉，处理请求时出现错误，请重试。"}


def _keyword_route(user_message: str) -> dict | None:
    """关键词预匹配 — 小模型不可靠时的兜底，直接跳过 LLM 路由"""
    import re
    msg = user_message.strip()

    m = re.match(r"^(.{1,4})(?:现在|目前|当前)?在(?:哪|哪里|哪儿|什么地方)\??$", msg)
    if m:
        name = m.group(1).strip()
        if name:
            return {"intent": "function_call", "function": "query_personnel_locations", "params": {"name": name}}

    if re.match(r".*(?:分布|统计).*", msg):
        return {"intent": "function_call", "function": "query_location_stats", "params": {}}

    if re.match(r".*(?:名单|全部人员|人员列表|所有人员).*", msg):
        return {"intent": "function_call", "function": "query_personnel_list", "params": {}}

    if re.match(r".*地震.*|.*地震了吗.*", msg):
        return {"intent": "function_call", "function": "query_earthquake_recent", "params": {"limit": 10}}

    return None


def _get_client() -> OpenAI:
    return OpenAI(base_url=settings.lm_studio_base_url, api_key="lm-studio", timeout=120.0)


async def _execute_function_stream(decision: dict, user_message: str):
    """执行函数查询，返回富化后的自然语言摘要（跳过 LLM 二次生成避免小模型幻觉）"""
    func_name = decision.get("function", "")
    params = decision.get("params", {})

    try:
        raw_data = await _execute_async_function(func_name, params)
    except Exception as e:
        logger.exception(f"Function execution failed: {func_name}")
        yield _sse({"status": "done", "text": f"查询时出现问题: {str(e)}"})
        return

    enriched = enrich(func_name, raw_data)
    summary = enriched.pop("summary", "")
    if not summary:
        summary = json.dumps(raw_data, ensure_ascii=False, indent=2)

    yield _sse({"status": "streaming", "text": summary[:1200]})
    yield _sse({"status": "done"})


async def chat_stream(user_message: str) -> AsyncGenerator[str, None]:
    client = _get_client()
    model = settings.lm_studio_model

    yield _sse({"status": "thinking", "text": "正在分析问题..."})

    decision = _keyword_route(user_message)
    if decision:
        yield _sse({"status": "thinking", "text": "正在查询数据..."})
        async for evt in _execute_function_stream(decision, user_message):
            yield evt
        return

    try:
        router_resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": ROUTER_SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0.1,
            max_tokens=1500,
        )
        msg = router_resp.choices[0].message
        router_text = msg.content or getattr(msg, "reasoning_content", None) or "{}"

        try:
            decision = _parse_llm_json(router_text)
        except Exception:
            decision = {"intent": "chat", "reply": "抱歉，处理您的请求时出现了问题，请换个方式再试一次。"}

        if decision.get("intent") == "deny":
            yield _sse({"status": "done", "text": decision.get("reply", "抱歉，我是气象安全助手，仅能回答与野外作业安全相关的问题。")})
            return

        if decision.get("intent") == "chat":
            yield _sse({"status": "done", "text": decision.get("reply", "你好，有什么可以帮助你的？")})
            return

        yield _sse({"status": "thinking", "text": "正在查询数据..."})
        async for evt in _execute_function_stream(decision, user_message):
            yield evt

    except Exception as e:
        logger.exception("AI chat error")
        yield _sse({"status": "done", "text": f"AI 服务暂不可用: {str(e)}"})


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
