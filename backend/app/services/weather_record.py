import asyncio
import logging
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.orm.attributes import flag_modified

from app.database import SessionLocal
from app.models import Personnel, LocationReport, Vehicle, VehicleTrack, WeatherAlert, WeatherRecord, VehicleWeatherRecord
from app.services.weather import get_weather, get_forecast, reverse_geocode
from app.services.monitor import _detect_anomaly, _broadcast_alert
from app.services.sms import send_sms

logger = logging.getLogger(__name__)


async def _fetch_weather_for_city(city: str) -> tuple[str, dict | None, list | None]:
    live = None
    forecast = None
    try:
        live = await get_weather(city)
    except Exception as e:
        logger.warning("获取 %s 实时天气异常: %s", city, e)
    try:
        forecast = await get_forecast(city)
    except Exception as e:
        logger.warning("获取 %s 预报异常: %s", city, e)
    return city, live, forecast


async def _fetch_batch(cities: set[str]) -> tuple[dict[str, dict], dict[str, list], list[str]]:
    weather_cache: dict[str, dict] = {}
    forecast_cache: dict[str, list] = {}
    failed: list[str] = []

    tasks = [_fetch_weather_for_city(c) for c in cities]
    results = await asyncio.gather(*tasks)

    for city, live, forecast in results:
        if live:
            weather_cache[city] = live
        else:
            failed.append(city)
        if forecast:
            forecast_cache[city] = forecast

    return weather_cache, forecast_cache, failed


def _query_latest_reports(db: Session, personnel_ids: list[int]) -> dict[int, LocationReport]:
    if not personnel_ids:
        return {}
    subq = (
        db.query(
            LocationReport.personnel_id,
            func.max(LocationReport.created_at).label("max_time"),
        )
        .filter(LocationReport.personnel_id.in_(personnel_ids))
        .group_by(LocationReport.personnel_id)
        .subquery()
    )
    rows = (
        db.query(LocationReport)
        .join(subq, (LocationReport.personnel_id == subq.c.personnel_id)
              & (LocationReport.created_at == subq.c.max_time))
        .all()
    )
    return {r.personnel_id: r for r in rows}


def _query_latest_weather_records(db: Session, personnel_ids: list[int]) -> dict[int, WeatherRecord]:
    if not personnel_ids:
        return {}
    subq = (
        db.query(
            WeatherRecord.personnel_id,
            func.max(WeatherRecord.fetched_at).label("max_time"),
        )
        .filter(WeatherRecord.personnel_id.in_(personnel_ids))
        .group_by(WeatherRecord.personnel_id)
        .subquery()
    )
    rows = (
        db.query(WeatherRecord)
        .join(subq, (WeatherRecord.personnel_id == subq.c.personnel_id)
              & (WeatherRecord.fetched_at == subq.c.max_time))
        .all()
    )
    return {r.personnel_id: r for r in rows}


def _record_weather_snapshots(
    db: Session,
    person_city: dict[int, dict],
    weather_cache: dict[str, dict],
    forecast_cache: dict[str, list],
    now: datetime,
    latest_reports: dict[int, LocationReport],
) -> int:
    """Stage A: 仅写入天气快照 — WeatherRecord + 更新 LocationReport.weather_info"""
    count = 0
    for pid, info in person_city.items():
        city = info["city"]
        live = weather_cache.get(city)
        if not live:
            continue

        db.add(WeatherRecord(
            personnel_id=pid,
            city=city,
            live_weather=live,
            forecast=forecast_cache.get(city, []),
            fetched_at=now,
        ))
        count += 1

        report = latest_reports.get(pid)
        if report:
            report.weather_info = live
            flag_modified(report, "weather_info")

    return count


def _record_vehicle_snapshots(
    db: Session,
    vehicle_city: dict[int, str],
    weather_cache: dict[str, dict],
    forecast_cache: dict[str, list],
    now: datetime,
) -> int:
    count = 0
    for vid, city in vehicle_city.items():
        live = weather_cache.get(city)
        if not live:
            continue
        db.add(VehicleWeatherRecord(
            vehicle_id=vid,
            city=city,
            live_weather=live,
            forecast=forecast_cache.get(city, []),
            fetched_at=now,
        ))
        count += 1
    return count


async def _detect_and_create_alerts(
    db: Session,
    person_city: dict[int, dict],
    existing_weather: dict[int, WeatherRecord],
    weather_cache: dict[str, dict],
    latest_reports: dict[int, LocationReport],
) -> int:
    """Stage B: 对比最近两次 WeatherRecord → 检测异常 → 创建告警"""
    count = 0
    for pid, info in person_city.items():
        existing = existing_weather.get(pid)
        if not existing or not existing.live_weather:
            continue

        city = info["city"]
        new_live = weather_cache.get(city)
        if not new_live:
            continue

        report = latest_reports.get(pid)

        anomaly = _detect_anomaly(existing.live_weather, new_live)
        if not anomaly:
            continue

        alert = WeatherAlert(
            personnel_id=pid,
            location_report_id=report.id if report else None,
            level=anomaly["level"],
            temperature_change=anomaly["temperature_change"],
            weather_change=anomaly["weather_change"],
            message=f"[{info['name']}|{city}] {anomaly['message']}",
        )
        if info.get("phone") and anomaly["level"] in ("extreme", "severe"):
            sms_content = f"{info['name']}您好，您所在地区天气发生严重变化，请您做好应对措施，保障出行安全。"
            try:
                alert.sent_sms = await send_sms(info["phone"], sms_content)
            except Exception:
                logger.warning("SMS 发送失败: %s", info["phone"])
        db.add(alert)
        count += 1
        await _broadcast_alert({
            "id": alert.id,
            "personnel_id": alert.personnel_id,
            "personnel_name": info["name"],
            "level": alert.level,
            "temperature_change": alert.temperature_change,
            "weather_change": alert.weather_change,
            "message": alert.message,
        })

    return count


async def update_all_weather() -> dict:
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
        latest = (
            db.query(LocationReport, Personnel.name, Personnel.phone)
            .join(Personnel, LocationReport.personnel_id == Personnel.id)
            .join(
                subq,
                (LocationReport.personnel_id == subq.c.personnel_id)
                & (LocationReport.created_at == subq.c.max_time),
            )
            .all()
        )
        person_city: dict[int, dict] = {}
        for r, name, phone in latest:
            person_city[r.personnel_id] = {
                "name": name,
                "city": r.city or "北京",
                "phone": phone,
            }

        vehicle_subq = (
            db.query(
                VehicleTrack.vehicle_id,
                func.max(VehicleTrack.recorded_at).label("max_time"),
            )
            .group_by(VehicleTrack.vehicle_id)
            .subquery()
        )
        vehicle_latest = (
            db.query(VehicleTrack, Vehicle.plate)
            .join(Vehicle, VehicleTrack.vehicle_id == Vehicle.id)
            .join(
                vehicle_subq,
                (VehicleTrack.vehicle_id == vehicle_subq.c.vehicle_id)
                & (VehicleTrack.recorded_at == vehicle_subq.c.max_time),
            )
            .filter(Vehicle.is_reporting == True)
            .all()
        )
        vehicle_positions: dict[int, dict] = {}
        for track, plate in vehicle_latest:
            vehicle_positions[track.vehicle_id] = {
                "plate": plate,
                "lng": track.longitude,
                "lat": track.latitude,
            }
    finally:
        db.close()

    if not person_city and not vehicle_positions:
        return {"status": "no_data", "message": "没有人员位置数据和车辆轨迹数据"}

    vehicle_city: dict[int, str] = {}
    all_cities: set[str] = set()

    async def _resolve_vehicle(vid: int, lng: float, lat: float):
        city = await reverse_geocode(lng, lat)
        return vid, city or "未知"

    if vehicle_positions:
        results = await asyncio.gather(*[
            _resolve_vehicle(vid, v["lng"], v["lat"])
            for vid, v in vehicle_positions.items()
        ])
        for vid, city in results:
            vehicle_city[vid] = city
            if city != "未知":
                all_cities.add(city)

    for info in person_city.values():
        all_cities.add(info["city"])

    weather_cache, forecast_cache, failed_cities = await _fetch_batch(all_cities)

    if failed_cities:
        logger.info("第一批失败 %d 个城市，开始重试: %s", len(failed_cities), failed_cities)
        await asyncio.sleep(2)
        retry_weather, retry_forecast, still_failed = await _fetch_batch(set(failed_cities))
        weather_cache.update(retry_weather)
        forecast_cache.update(retry_forecast)
        failed_cities = still_failed

    now = datetime.now()
    records_created = 0
    vehicle_records = 0
    alerts_generated = 0

    db2: Session = SessionLocal()
    try:
        pids = list(person_city.keys())
        existing_weather = _query_latest_weather_records(db2, pids)
        latest_reports = _query_latest_reports(db2, pids)

        records_created = _record_weather_snapshots(
            db2, person_city, weather_cache, forecast_cache, now, latest_reports)
        vehicle_records = _record_vehicle_snapshots(
            db2, vehicle_city, weather_cache, forecast_cache, now)
        db2.flush()

        alerts_generated = await _detect_and_create_alerts(
            db2, person_city, existing_weather, weather_cache, latest_reports)

        db2.commit()
    except Exception:
        logger.exception("保存天气记录失败")
        db2.rollback()
    finally:
        db2.close()

    return {
        "status": "ok",
        "cities_checked": len(all_cities),
        "cities_failed": len(failed_cities),
        "failed_cities": failed_cities,
        "records_created": records_created,
        "vehicle_records_created": vehicle_records,
        "alerts_generated": alerts_generated,
        "fetched_at": now.isoformat(),
    }


async def check_personnel_weather(personnel_id: int) -> dict | None:
    """单人员天气检查：拉取天气 → 记录快照 → 对比异常 → 告警"""
    db = SessionLocal()
    try:
        personnel = db.query(Personnel).filter(Personnel.id == personnel_id).first()
        if not personnel:
            return None

        latest = (
            db.query(LocationReport)
            .filter(LocationReport.personnel_id == personnel_id)
            .order_by(LocationReport.created_at.desc())
            .first()
        )
        if not latest:
            return None

        city = latest.city or "北京"
        new_weather = await get_weather(city)
        if not new_weather:
            return None

        forecast = None
        try:
            forecast = await get_forecast(city)
        except Exception as e:
            logger.warning("获取 %s 预报失败: %s", city, e)

        now = datetime.now()
        db.add(WeatherRecord(
            personnel_id=personnel_id,
            city=city,
            live_weather=new_weather,
            forecast=forecast or [],
            fetched_at=now,
        ))
        latest.weather_info = new_weather
        flag_modified(latest, "weather_info")
        db.flush()

        old_wr = (
            db.query(WeatherRecord)
            .filter(WeatherRecord.personnel_id == personnel_id)
            .order_by(WeatherRecord.fetched_at.desc())
            .offset(1)
            .first()
        )

        if not old_wr or not old_wr.live_weather:
            db.commit()
            return None

        anomaly = _detect_anomaly(old_wr.live_weather, new_weather)
        if not anomaly:
            db.commit()
            return None

        alert = WeatherAlert(
            personnel_id=personnel_id,
            location_report_id=latest.id,
            level=anomaly["level"],
            temperature_change=anomaly["temperature_change"],
            weather_change=anomaly["weather_change"],
            message=f"[{personnel.name}|{city}] {anomaly['message']}",
        )

        if personnel.phone and anomaly["level"] in ("extreme", "severe"):
            sms_content = f"{personnel.name}您好，您所在地区天气发生严重变化，请您做好应对措施，保障出行安全。"
            try:
                alert.sent_sms = await send_sms(personnel.phone, sms_content)
            except Exception:
                logger.warning("SMS 发送失败: %s", personnel.phone)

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
        db.close()


def get_latest_weather(personnel_id: int) -> dict | None:
    db: Session = SessionLocal()
    try:
        record = (
            db.query(WeatherRecord)
            .filter(WeatherRecord.personnel_id == personnel_id)
            .order_by(WeatherRecord.fetched_at.desc())
            .first()
        )
        if not record:
            return None
        return {
            "city": record.city,
            "live_weather": record.live_weather,
            "forecast": record.forecast,
            "fetched_at": record.fetched_at.isoformat() if record.fetched_at else None,
        }
    finally:
        db.close()


def get_latest_vehicle_weather(vehicle_id: int) -> dict | None:
    db: Session = SessionLocal()
    try:
        record = (
            db.query(VehicleWeatherRecord)
            .filter(VehicleWeatherRecord.vehicle_id == vehicle_id)
            .order_by(VehicleWeatherRecord.fetched_at.desc())
            .first()
        )
        if not record:
            return None
        return {
            "city": record.city,
            "live_weather": record.live_weather,
            "forecast": record.forecast,
            "fetched_at": record.fetched_at.isoformat() if record.fetched_at else None,
        }
    finally:
        db.close()


def get_last_update_time() -> str | None:
    db: Session = SessionLocal()
    try:
        latest = (
            db.query(WeatherRecord.fetched_at)
            .order_by(WeatherRecord.fetched_at.desc())
            .first()
        )
        if latest and latest[0]:
            return latest[0].isoformat()
        return None
    finally:
        db.close()
