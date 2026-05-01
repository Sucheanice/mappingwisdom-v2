import asyncio
import logging
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.orm.attributes import flag_modified

import httpx

from app.config import settings
from app.database import SessionLocal
from app.models import Personnel, LocationReport, Vehicle, VehicleTrack, WeatherAlert, WeatherRecord, VehicleWeatherRecord
from app.services.weather import get_weather, get_forecast, reverse_geocode
from app.services.sms import send_sms

logger = logging.getLogger(__name__)

EXTREME_WEATHER_KEYWORDS = ["暴雨", "暴雪", "沙尘暴", "台风", "冰雹", "大雾", "霾"]

alert_callbacks: list = []
_alert_lock = asyncio.Lock()


def on_alert(callback):
    alert_callbacks.append(callback)


async def _broadcast_alert(alert: dict):
    async with _alert_lock:
        cbs = alert_callbacks.copy()
    for cb in cbs:
        try:
            await cb(alert)
        except Exception:
            logger.exception("Alert callback error")


def _detect_anomaly(old_weather: dict, new_weather: dict) -> dict | None:
    if not old_weather or not new_weather:
        return None

    try:
        old_temp = float(old_weather.get("temperature", 0))
        new_temp = float(new_weather.get("temperature", 0))
    except (ValueError, TypeError):
        return None

    temp_diff = abs(new_temp - old_temp)
    old_desc = old_weather.get("weather", "")
    new_desc = new_weather.get("weather", "")

    level = None
    message = ""

    for kw in EXTREME_WEATHER_KEYWORDS:
        if kw in new_desc:
            level = "extreme"
            message = f"检测到极端天气: {new_desc}"
            break

    if not level and temp_diff >= 20:
        level = "extreme"
        message = f"温度剧烈变化: {old_temp}°C → {new_temp}°C (变化{temp_diff:.0f}°C)"
    elif not level and temp_diff >= 15:
        level = "severe"
        message = f"温度显著变化: {old_temp}°C → {new_temp}°C (变化{temp_diff:.0f}°C)"
    elif not level and temp_diff >= 10:
        level = "normal"
        message = f"温度变化: {old_temp}°C → {new_temp}°C (变化{temp_diff:.0f}°C)"

    if not level:
        old_is_bad = any(kw in old_desc for kw in ["雨", "雪", "暴", "沙"])
        new_is_bad = any(kw in new_desc for kw in ["雨", "雪", "暴", "沙"])
        if not old_is_bad and new_is_bad:
            level = "severe"
            message = f"天气转坏: {old_desc} → {new_desc}"

    if not level:
        return None

    return {
        "level": level,
        "temperature_change": f"{old_temp}°C → {new_temp}°C",
        "weather_change": f"{old_desc} → {new_desc}",
        "message": message,
    }


async def check_personnel_weather(personnel_id: int, db: Session | None = None, weather_cache: dict[str, dict] | None = None) -> dict | None:
    close_db = db is None
    if db is None:
        db = SessionLocal()
    try:
        personnel = db.query(Personnel).filter(Personnel.id == personnel_id).first()
        if not personnel:
            return None

        reports = (
            db.query(LocationReport)
            .filter(LocationReport.personnel_id == personnel_id)
            .order_by(LocationReport.created_at.desc())
            .limit(2)
            .all()
        )
        if not reports:
            return None

        latest = reports[0]
        old_weather = reports[1].weather_info if len(reports) > 1 else {}

        city = latest.city or "北京"
        if weather_cache is not None:
            new_weather = weather_cache.get(city)
        else:
            new_weather = await get_weather(city)
        if not new_weather:
            return None

        latest.weather_info = new_weather
        flag_modified(latest, "weather_info")

        # Persist historical weather record
        forecast = None
        try:
            forecast = await get_forecast(city)
        except Exception as e:
            logger.warning("获取 %s 预报失败: %s", city, e)
        wr = WeatherRecord(
            personnel_id=personnel_id,
            city=city,
            live_weather=new_weather,
            forecast=forecast or [],
            fetched_at=datetime.now(),
        )
        db.add(wr)
        db.commit()

        anomaly = _detect_anomaly(old_weather, new_weather)
        if not anomaly:
            return None

        alert = WeatherAlert(
            personnel_id=personnel_id,
            location_report_id=latest.id,
            level=anomaly["level"],
            temperature_change=anomaly["temperature_change"],
            weather_change=anomaly["weather_change"],
            message=anomaly["message"],
        )

        if personnel.phone:
            sms_content = f"作业员您好，您所在地区天气发生{anomaly['level']}变化，请您做好应对措施，保障出行安全。"
            success = await send_sms(personnel.phone, sms_content)
            alert.sent_sms = success

        db.add(alert)
        db.commit()
        db.refresh(alert)

        alert_data = {
            "id": alert.id,
            "personnel_id": alert.personnel_id,
            "personnel_name": personnel.name,
            "level": alert.level,
            "temperature_change": alert.temperature_change,
            "weather_change": alert.weather_change,
            "message": alert.message,
            "sent_sms": alert.sent_sms,
            "created_at": alert.created_at.isoformat(),
        }
        await _broadcast_alert(alert_data)
        return alert_data

    finally:
        if close_db:
            db.close()


async def start_monitor():
    if not settings.enable_auto_monitor:
        logger.info("自动天气监控已禁用 (ENABLE_AUTO_MONITOR=false)")
        return
    _conn_failures = 0
    while True:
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
            latest_cities = (
                db.query(LocationReport.personnel_id, LocationReport.city)
                .join(
                    subq,
                    (LocationReport.personnel_id == subq.c.personnel_id)
                    & (LocationReport.created_at == subq.c.max_time),
                )
                .all()
            )
            person_city = {pid: (city or "北京") for pid, city in latest_cities}

            # Vehicle latest positions (same session, before close)
            v_subq = (
                db.query(
                    VehicleTrack.vehicle_id,
                    func.max(VehicleTrack.recorded_at).label("max_time"),
                )
                .group_by(VehicleTrack.vehicle_id)
                .subquery()
            )
            vehicle_positions = (
                db.query(VehicleTrack.vehicle_id, VehicleTrack.latitude, VehicleTrack.longitude)
                .join(
                    v_subq,
                    (VehicleTrack.vehicle_id == v_subq.c.vehicle_id)
                    & (VehicleTrack.recorded_at == v_subq.c.max_time),
                )
                .all()
            )
        finally:
            db.close()

        # Parallel reverse geocode vehicles
        vehicle_city: dict[int, str] = {}

        async def _resolve_vehicle(vid: int, lng: float, lat: float):
            city = await reverse_geocode(lng, lat)
            return vid, city

        if vehicle_positions:
            results = await asyncio.gather(*[
                _resolve_vehicle(vid, lng, lat) for vid, lat, lng in vehicle_positions
            ])
            for vid, city in results:
                if city:
                    vehicle_city[vid] = city

        unique_cities = set(person_city.values()) | set(vehicle_city.values())
        weather_cache: dict[str, dict] = {}
        forecast_cache: dict[str, list] = {}
        failed_cities = 0

        async def _fetch_one(city: str):
            nonlocal _conn_failures, failed_cities
            try:
                w = await get_weather(city)
                if w:
                    weather_cache[city] = w
                    _conn_failures = 0
                else:
                    failed_cities += 1
            except (httpx.ConnectError, httpx.ConnectTimeout):
                _conn_failures += 1
                failed_cities += 1
                if _conn_failures == 1:
                    logger.warning("无法连接天气 API，请检查网络或 Amap Key 配置")
                elif _conn_failures % 10 == 0:
                    logger.warning(f"天气 API 持续不可用 (已累计 {_conn_failures} 次)")
            except Exception as e:
                _conn_failures += 1
                failed_cities += 1
                logger.warning("获取城市 %s 的天气异常: %s", city, e)

            # Also fetch forecast (deduped by city)
            try:
                f = await get_forecast(city)
                if f:
                    forecast_cache[city] = f
            except Exception as e:
                logger.warning("获取城市 %s 预报异常: %s", city, e)

        await asyncio.gather(*[_fetch_one(c) for c in unique_cities])

        # Retry failed cities
        if failed_cities > 0:
            logger.info("监控: %d 个城市天气获取失败，稍后重试", failed_cities)

        db2: Session = SessionLocal()
        try:
            now = datetime.now()
            for pid in person_city:
                try:
                    await check_personnel_weather(pid, db=db2, weather_cache=weather_cache)
                except Exception:
                    logger.exception(f"Weather check failed for personnel {pid}")

            # Vehicle weather records (use cached forecasts)
            for vid, city in vehicle_city.items():
                live = weather_cache.get(city)
                if not live:
                    continue
                db2.add(VehicleWeatherRecord(
                    vehicle_id=vid,
                    city=city,
                    live_weather=live,
                    forecast=forecast_cache.get(city, []),
                    fetched_at=now,
                ))
            db2.commit()
        finally:
            db2.close()

        await asyncio.sleep(settings.weather_monitor_interval)
