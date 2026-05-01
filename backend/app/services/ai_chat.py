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
from app.models import Personnel, LocationReport, WeatherAlert
from app.services.weather import get_weather

logger = logging.getLogger(__name__)

ROUTER_SYSTEM_PROMPT = """你是气象安全系统的智能路由助手。分析用户意图，返回 JSON。

规则：
1. 如果用户想查询人员位置、天气、告警等需要查询数据的问题，返回 function_call
2. 如果用户是闲聊、打招呼、问系统功能，返回 chat
3. 严格返回以下 JSON 格式，不要包含任何其他文字：

{"intent": "function_call", "function": "函数名", "params": {"key": "value"}}
或
{"intent": "chat", "reply": "你的简短回复（50字以内）"}

可用的函数和说明：
- query_personnel_locations: 查询人员位置。params: {name: "人员姓名"}，name可选，不传查全部。
- query_weather_current: 查询指定城市或人员的当前天气。params: {city: "城市名"} 或 {personnel_name: "姓名"}。
- query_weather_alerts: 查询天气告警记录。params: {hours: 24} 最近多少小时，默认24。
- query_personnel_list: 查询所有人员列表。params: {}。
- query_location_stats: 统计各地区人员分布。params: {}。
- analyze_risk: 综合分析某个城市或人员的风险。params: {target: "城市或姓名"}。
"""

CHAT_SYSTEM_PROMPT = """你是气象安全智能助手，为野外作业管理人员提供服务。

回答规则：
1. 根据提供的数据回答用户问题，数据可靠
2. 回复自然、简洁，中文回答，100字以内
3. 如果数据不足以回答，诚实说明
4. 涉及安全建议时要明确、可操作

当前可用数据：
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


FUNCTION_HANDLERS = {
    "query_personnel_locations": lambda **kw: _query_personnel_locations(kw.get("name")),
    "query_weather_alerts": lambda **kw: _query_weather_alerts(int(kw.get("hours", 24))),
    "query_personnel_list": lambda **kw: _query_personnel_list(),
    "query_location_stats": lambda **kw: _query_location_stats(),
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


_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(base_url=settings.lm_studio_base_url, api_key="lm-studio", timeout=30.0)
    return _client


async def chat_stream(user_message: str) -> AsyncGenerator[str, None]:
    client = _get_client()
    model = settings.lm_studio_model

    yield _sse({"status": "thinking", "text": "正在分析问题..."})

    try:
        router_resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": ROUTER_SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0.1,
            max_tokens=800,
        )
        msg = router_resp.choices[0].message
        router_text = msg.content or getattr(msg, "reasoning_content", None) or "{}"

        try:
            decision = _parse_llm_json(router_text)
        except Exception:
            decision = {"intent": "chat", "reply": "抱歉，处理您的请求时出现了问题，请换个方式再试一次。"}

        if decision.get("intent") == "chat":
            yield _sse({"status": "done", "text": decision.get("reply", "你好，有什么可以帮助你的？")})
            return

        func_name = decision.get("function", "")
        params = decision.get("params", {})
        yield _sse({"status": "thinking", "text": f"正在查询数据..."})

        try:
            data = await _execute_async_function(func_name, params)
        except Exception as e:
            logger.exception(f"Function execution failed: {func_name}")
            yield _sse({"status": "done", "text": f"查询时出现问题: {str(e)}"})
            return

        context_str = json.dumps(data, ensure_ascii=False, indent=2)
        truncated = context_str[:3000]
        chat_messages = [
            {
                "role": "system",
                "content": CHAT_SYSTEM_PROMPT.format(context=truncated),
            },
            {"role": "user", "content": user_message},
        ]

        yield _sse({"status": "streaming"})

        stream = client.chat.completions.create(
            model=model,
            messages=chat_messages,
            temperature=0.7,
            max_tokens=1200,
            stream=True,
        )

        for chunk in stream:
            delta = chunk.choices[0].delta
            if delta.content:
                yield _sse({"status": "streaming", "text": delta.content})

        yield _sse({"status": "done"})

    except Exception as e:
        logger.exception("AI chat error")
        yield _sse({"status": "done", "text": f"AI 服务暂不可用: {str(e)}"})


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
