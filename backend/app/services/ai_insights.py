"""
AI 数据富化层 - 将结构化数据转为自然语言摘要，降低 LLM 分析负担
"""
import json


def enrich(func_name: str, raw_data: dict) -> dict:
    """入口：根据函数名选择对应的富化策略"""
    enricher = _ENRICHERS.get(func_name)
    if not enricher:
        return raw_data
    return enricher(raw_data)


def summarize_personnel_locations(data: dict) -> dict:
    """人员位置 → 自然语言摘要"""
    personnel = data.get("personnel", [])
    if not personnel:
        return {"summary": "当前无人员位置数据。", "details": []}

    by_city: dict[str, list[dict]] = {}
    temps: list[float] = []
    offline: list[str] = []

    for p in personnel:
        if not p.get("has_location") or "city" not in p:
            offline.append(p["name"])
            continue
        city = p["city"] or "未知"
        by_city.setdefault(city, []).append(p)
        if p.get("weather", {}).get("temperature"):
            try:
                temps.append(float(p["weather"]["temperature"]))
            except (ValueError, TypeError):
                pass

    parts: list[str] = []
    parts.append(f"共{len(personnel)}名人员。")

    if offline:
        parts.append(f"离线人员（{len(offline)}人）：{'、'.join(offline[:8])}。")

    for city, members in by_city.items():
        names = "、".join(m["name"] for m in members[:5])
        if len(members) > 5:
            names += f"等{len(members)}人"
        parts.append(f"{city}：{names}")

        weather_samples = [m["weather"] for m in members if m.get("weather")]
        if weather_samples:
            w = weather_samples[0]
            parts[-1] += f"，{w.get('weather', '')} {w.get('temperature', '')}°C"

    if temps:
        hottest = max(temps)
        coldest = min(temps)
        if hottest - coldest >= 5:
            parts.append(f"温度跨度大，最高{hottest:.0f}°C，最低{coldest:.0f}°C。")

    summary = "\n".join(parts)
    return {"summary": summary[:1200], "personnel": data["personnel"], "total": data["total"]}


def summarize_personnel_list(data: dict) -> dict:
    """人员列表 → 自然语言摘要"""
    personnel = data.get("personnel", [])
    if not personnel:
        return {"summary": "系统中暂无人员记录。", "personnel": [], "total": 0}

    names = [p["name"] for p in personnel]
    summary = f"系统共登记{len(names)}名作业人员：{'、'.join(names[:20])}"
    if len(names) > 20:
        summary += f"等{len(names)}人"
    summary += "。"
    return {"summary": summary, "personnel": data["personnel"], "total": data["total"]}


def summarize_weather_current(data: dict) -> dict:
    """天气查询 → 富化摘要"""
    weather = data.get("weather")
    if not weather:
        return {"summary": f"未能获取{data.get('city', '未知')}的天气数据。", **data}

    city = data["city"]
    temp = weather.get("temperature", "")
    desc = weather.get("weather", "")
    humidity = weather.get("humidity", "")
    wind_dir = weather.get("winddirection", "")
    wind_power = weather.get("windpower", "")
    feels_like = weather.get("feelsLike", "")
    pressure = weather.get("pressure", "")
    visibility = weather.get("visibility", "")

    parts = [f"{city}当前{desc}，气温{temp}°C"]
    if feels_like:
        parts.append(f"体感{feels_like}°C")
    if humidity:
        parts.append(f"湿度{humidity}%")
    if wind_dir or wind_power:
        parts.append(f"{wind_dir}{wind_power}级")

    safety_hints = []
    if temp:
        try:
            t = float(temp)
            if t >= 38:
                safety_hints.append("极端高温，禁止户外作业")
            elif t >= 35:
                safety_hints.append("高温预警，建议减少户外作业时长")
            elif t <= -15:
                safety_hints.append("极寒天气，注意防冻和装备保温")
            elif t <= -5:
                safety_hints.append("寒冷天气，注意保暖和路面结冰")
        except (ValueError, TypeError):
            pass

    for kw, hint in [("暴雨", "暴雨预警，注意山洪和滑坡"), ("暴雪", "暴雪预警，注意交通阻断"),
                      ("沙尘暴", "沙尘暴预警，建议佩戴防护装备"),
                      ("大雾", "大雾预警，能见度低，注意交通安全"),
                      ("冰雹", "冰雹预警，注意躲避"),
                      ("台风", "台风预警，立即撤离至安全区域")]:
        if kw in desc:
            safety_hints.append(hint)

    if safety_hints:
        parts.append("| 安全提示：" + "；".join(safety_hints))

    if visibility:
        try:
            v = float(visibility)
            if v < 1:
                parts.append("| 能见度极低(" + visibility + "km)，行车危险")
        except (ValueError, TypeError):
            pass

    summary = "，".join(parts) + "。"
    return {"summary": summary[:800], **data}


def summarize_weather_alerts(data: dict) -> dict:
    """告警记录 → 分析摘要"""
    alerts = data.get("alerts", [])
    total = data.get("total", 0)
    hours = data.get("hours", 24)

    if not alerts:
        return {"summary": f"最近{hours}小时内无天气告警，系统运行正常。", "alerts": [], "total": 0, "hours": hours}

    by_level: dict[str, int] = {}
    by_person: dict[int, list[dict]] = {}
    for a in alerts:
        by_level[a["level"]] = by_level.get(a["level"], 0) + 1
        by_person.setdefault(a["personnel_id"], []).append(a)

    parts = [f"最近{hours}小时内共产生{total}条告警。"]
    level_names = {"extreme": "极端", "severe": "严重", "normal": "普通"}
    level_parts = [f"{level_names.get(k, k)}{v}条" for k, v in by_level.items()]
    parts.append("分为：" + "、".join(level_parts) + "。")

    extreme_msgs = [a["message"] for a in alerts if a["level"] in ("extreme", "severe")][:5]
    if extreme_msgs:
        parts.append("最严重告警：" + "；".join(extreme_msgs) + "。")

    multi_alert_pids = [pid for pid, al in by_person.items() if len(al) >= 2]
    if multi_alert_pids:
        parts.append(f"有{len(multi_alert_pids)}名人员涉及多条告警，需重点关注。")

    summary = "".join(parts)
    return {"summary": summary[:1000], "alerts": alerts, "total": total, "hours": hours}


def summarize_location_stats(data: dict) -> dict:
    """人员分布统计 → 区域分析摘要"""
    regions = data.get("regions", [])
    total_personnel = data.get("total_personnel", 0)

    if not regions:
        return {"summary": "暂无人员分布数据。", "regions": [], "total_regions": 0, "total_personnel": 0}

    parts = [f"共{total_personnel}名人员分布在{len(regions)}个区域。"]
    concentration = []
    for r in regions:
        concentration.append(f"{r['city']}{r['count']}人")

    parts.append("分布：" + "、".join(concentration[:10]) + "。")

    max_region = max(regions, key=lambda r: r["count"])
    if max_region["count"] >= total_personnel * 0.3:
        parts.append(f"人员集中在{max_region['city']}，约占{max_region['count'] / total_personnel * 100:.0f}%，分散度较低。")

    if len(regions) >= 5:
        parts.append("区域覆盖较广，需关注各区域气象差异。")

    summary = "\n".join(parts)
    return {"summary": summary[:800], "regions": regions, "total_regions": data["total_regions"], "total_personnel": total_personnel}


def summarize_earthquake_recent(data: dict) -> dict:
    """最近地震 → 自然语言摘要"""
    quakes = data.get("earthquakes", [])
    if not quakes:
        return {"summary": "近期无地震记录。", "earthquakes": [], "total": 0}

    parts = [f"最近记录了{len(quakes)}次地震。"]
    for q in quakes[:5]:
        parts.append(f"M{q['magnitude']:.1f} {q['hypo_center']} (深度{q['depth']}km) {q.get('origin_time', '')}")
    if len(quakes) > 5:
        parts.append(f"...共{len(quakes)}次")

    summary = "\n".join(parts)
    return {"summary": summary[:1000], "earthquakes": quakes, "total": data["total"]}


def summarize_risk(data: dict) -> dict:
    """风险分析 → 综合风险评估摘要"""
    target = data.get("target", "")
    locations = data.get("locations", [])
    indicators = data.get("risk_indicators", {})

    if not locations:
        return {"summary": f"未找到与「{target}」相关的人员或位置信息。", **data}

    parts = [f"「{target}」风险分析报告：\n"]

    for loc in locations:
        city = loc.get("city", "未知")
        name = loc.get("personnel", "未知")
        parts.append(f"· {name}位于{city}")

        w = loc.get("weather")
        if w:
            parts[-1] += f"，当前{w.get('weather', '')} {w.get('temperature', '')}°C"
        parts[-1] += "。"

    extreme_count = indicators.get("extreme_weather_count", 0)
    alert_count = indicators.get("recent_alert_count", 0)

    risk_items = []
    if extreme_count > 0:
        risk_items.append(f"{extreme_count}个地点有极端天气")
    if alert_count > 0:
        risk_items.append(f"近期{7}天内{alert_count}条相关告警")

    if risk_items:
        parts.append("风险因素：" + "，".join(risk_items) + "。")

    total_score = len(risk_items) * 2 + extreme_count
    if total_score >= 4:
        parts.append("总体评估：高风险，建议暂停该区域作业。")
    elif total_score >= 2:
        parts.append("总体评估：中等风险，需密切关注天气变化。")
    else:
        parts.append("总体评估：低风险，可正常作业。")

    summary = "\n".join(parts)
    return {"summary": summary[:1200], **data}


_ENRICHERS = {
    "query_personnel_locations": summarize_personnel_locations,
    "query_weather_current": summarize_weather_current,
    "query_weather_alerts": summarize_weather_alerts,
    "query_personnel_list": summarize_personnel_list,
    "query_location_stats": summarize_location_stats,
    "analyze_risk": summarize_risk,
    "query_earthquake_recent": summarize_earthquake_recent,
}
