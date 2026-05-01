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
    """Batch-load latest LocationReport per personnel — avoids N+1."""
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
    """Batch-load latest WeatherRecord per personnel — avoids N+1."""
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
            db.query(LocationReport, Personnel.name)
            .join(Personnel, LocationReport.personnel_id == Personnel.id)
            .join(
                subq,
                (LocationReport.personnel_id == subq.c.personnel_id)
                & (LocationReport.created_at == subq.c.max_time),
            )
            .all()
        )
        person_city: dict[int, dict] = {}
        for r, name in latest:
            person_city[r.personnel_id] = {
                "name": name,
                "city": r.city or "北京",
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

    # Parallel reverse geocode for vehicles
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

    # First pass: fetch all cities in parallel
    weather_cache, forecast_cache, failed_cities = await _fetch_batch(all_cities)

    # Retry failed cities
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
        # Batch pre-load existing weather records and location reports (avoid N+1)
        pids = list(person_city.keys())
        existing_weather = _query_latest_weather_records(db2, pids)
        latest_reports = _query_latest_reports(db2, pids)

        for pid, info in person_city.items():
            city = info["city"]
            live = weather_cache.get(city)
            forecast = forecast_cache.get(city, [])

            if not live:
                continue

            existing = existing_weather.get(pid)

            record = WeatherRecord(
                personnel_id=pid,
                city=city,
                live_weather=live,
                forecast=forecast,
                fetched_at=now,
            )
            db2.add(record)
            records_created += 1

            latest_report = latest_reports.get(pid)
            if latest_report:
                latest_report.weather_info = live
                flag_modified(latest_report, "weather_info")

            if existing and existing.live_weather and latest_report:
                anomaly = _detect_anomaly(existing.live_weather, live)
                if anomaly:
                    alert = WeatherAlert(
                        personnel_id=pid,
                        location_report_id=latest_report.id if latest_report else None,
                        level=anomaly["level"],
                        temperature_change=anomaly["temperature_change"],
                        weather_change=anomaly["weather_change"],
                        message=anomaly["message"],
                    )
                    db2.add(alert)
                    alerts_generated += 1
                    await _broadcast_alert({
                        "id": alert.id,
                        "personnel_id": alert.personnel_id,
                        "personnel_name": info["name"],
                        "level": alert.level,
                        "temperature_change": alert.temperature_change,
                        "weather_change": alert.weather_change,
                        "message": alert.message,
                    })

        for vid, city in vehicle_city.items():
            live = weather_cache.get(city)
            forecast = forecast_cache.get(city, [])
            if not live:
                continue

            db2.add(VehicleWeatherRecord(
                vehicle_id=vid,
                city=city,
                live_weather=live,
                forecast=forecast,
                fetched_at=now,
            ))
            vehicle_records += 1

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
