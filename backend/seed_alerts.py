"""生成过去7天的天气预警种子数据到 weather_alerts 表"""
import random
import sys
import os
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.database import SessionLocal, init_db

init_db()
db = SessionLocal()

from app.models import Personnel, LocationReport, WeatherAlert
from sqlalchemy import func

PIDS = [p.id for p in db.query(Personnel.id).all()]
NOW = datetime.now()

personnel_info: dict[int, dict] = {}
for p in db.query(Personnel).all():
    name = p.name
    subq = (
        db.query(
            LocationReport.personnel_id,
            func.max(LocationReport.created_at).label("max_time"),
        )
        .filter(LocationReport.personnel_id == p.id)
        .group_by(LocationReport.personnel_id)
        .subquery()
    )
    latest = (
        db.query(LocationReport)
        .join(subq, (LocationReport.personnel_id == subq.c.personnel_id)
              & (LocationReport.created_at == subq.c.max_time))
        .first()
    )
    city = latest.city if latest and latest.city else "未知"
    personnel_info[p.id] = {"name": name, "city": city}

SCENARIOS = [
    {"level": "extreme", "temp": "22°C → 2°C", "weather": "晴 → 暴雪",
     "msg": "温度剧烈变化: 22°C → 2°C (变化20°C)"},
    {"level": "extreme", "temp": "3°C → 23°C", "weather": "阴 → 晴",
     "msg": "温度剧烈变化: 3°C → 23°C (变化20°C)"},
    {"level": "extreme", "temp": "-18°C → 2°C", "weather": "晴 → 大雪",
     "msg": "温度剧烈变化: -18°C → 2°C (变化20°C)"},
    {"level": "extreme", "temp": "25°C → 5°C", "weather": "多云 → 冰雹",
     "msg": "检测到极端天气: 冰雹"},
    {"level": "extreme", "temp": "30°C → 48°C", "weather": "晴 → 晴",
     "msg": "检测到极端高温: 48°C"},
    {"level": "extreme", "temp": "10°C → 10°C", "weather": "阴 → 沙尘暴",
     "msg": "检测到极端天气: 沙尘暴"},
    {"level": "extreme", "temp": "12°C → 12°C", "weather": "多云 → 台风",
     "msg": "检测到极端天气: 台风"},
    {"level": "extreme", "temp": "0°C → -25°C", "weather": "阴 → 小雪",
     "msg": "检测到极端低温: -25°C"},
    {"level": "extreme", "temp": "15°C → 15°C", "weather": "多云 → 大雾",
     "msg": "检测到极端天气: 大雾"},
    {"level": "extreme", "temp": "8°C → 8°C", "weather": "晴 → 大风",
     "msg": "检测到大风天气: 风力9级"},

    {"level": "severe", "temp": "18°C → 3°C", "weather": "阴 → 雨夹雪",
     "msg": "温度显著变化: 18°C → 3°C (变化15°C)"},
    {"level": "severe", "temp": "5°C → 20°C", "weather": "多云 → 晴",
     "msg": "温度显著变化: 5°C → 20°C (变化15°C)"},
    {"level": "severe", "temp": "20°C → 5°C", "weather": "晴 → 中雪",
     "msg": "温度显著变化: 20°C → 5°C (变化15°C)"},
    {"level": "severe", "temp": "12°C → 12°C", "weather": "阴 → 大雨",
     "msg": "天气转坏: 阴 → 大雨"},
    {"level": "severe", "temp": "8°C → 8°C", "weather": "多云 → 雷阵雨",
     "msg": "天气转坏: 多云 → 雷阵雨"},
    {"level": "severe", "temp": "15°C → 15°C", "weather": "晴 → 阵雨",
     "msg": "天气转坏: 晴 → 阵雨"},
    {"level": "severe", "temp": "10°C → 10°C", "weather": "晴 → 浮尘",
     "msg": "天气转坏: 晴 → 浮尘"},
    {"level": "severe", "temp": "5°C → 5°C", "weather": "阴 → 大雪",
     "msg": "天气转坏: 阴 → 大雪"},
    {"level": "severe", "temp": "22°C → 7°C", "weather": "晴 → 多云",
     "msg": "温度显著变化: 22°C → 7°C (变化15°C)"},
    {"level": "severe", "temp": "28°C → 28°C", "weather": "晴 → 大风",
     "msg": "检测到较强风力: 大风 风力7级"},

    {"level": "normal", "temp": "15°C → 5°C", "weather": "晴 → 多云",
     "msg": "温度变化: 15°C → 5°C (变化10°C)"},
    {"level": "normal", "temp": "8°C → 18°C", "weather": "阴 → 晴",
     "msg": "温度变化: 8°C → 18°C (变化10°C)"},
    {"level": "normal", "temp": "20°C → 10°C", "weather": "多云 → 阴",
     "msg": "温度变化: 20°C → 10°C (变化10°C)"},
    {"level": "normal", "temp": "12°C → 2°C", "weather": "阴 → 小雨",
     "msg": "温度变化: 12°C → 2°C (变化10°C)"},
    {"level": "normal", "temp": "0°C → 10°C", "weather": "小雪 → 阴",
     "msg": "温度变化: 0°C → 10°C (变化10°C)"},
]

inserted = 0
for i in range(45):
    s = random.choice(SCENARIOS)
    days_ago = random.randint(0, 6)
    hours_ago = random.randint(0, 23)
    ts = NOW - timedelta(days=days_ago, hours=hours_ago, minutes=random.randint(0, 59))
    pid = random.choice(PIDS)
    info = personnel_info.get(pid, {"name": "未知", "city": "未知"})
    prefix = f"[{info['name']}|{info['city']}] "

    alert = WeatherAlert(
        alert_type="weather",
        personnel_id=pid,
        level=s["level"],
        temperature_change=s["temp"],
        weather_change=s["weather"],
        message=prefix + s["msg"],
        sent_sms=random.choice([False, True]) if s["level"] in ("extreme", "severe") else False,
        created_at=ts,
    )
    db.add(alert)
    inserted += 1

db.commit()
db.close()
print(f"已插入 {inserted} 条历史天气预警（过去7天）")
