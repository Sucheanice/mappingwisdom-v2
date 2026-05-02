from datetime import date, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models import Personnel, Vehicle, WeatherAlert, LocationReport, WeatherRecord, EarthquakeEvent
from app.services.weather_record import get_last_update_time

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
def dashboard_summary(db: Session = Depends(get_db)):
    total_personnel = db.query(func.count(Personnel.id)).scalar() or 0
    checked_in_count = db.query(func.count(Personnel.id)).filter(Personnel.is_checked_in == True).scalar() or 0

    total_vehicles = db.query(func.count(Vehicle.id)).scalar() or 0
    reporting_vehicles = db.query(func.count(Vehicle.id)).filter(Vehicle.is_reporting == True).scalar() or 0

    today = date.today()
    tomorrow = today + timedelta(days=1)
    today_alerts = (
        db.query(func.count(WeatherAlert.id))
        .filter(WeatherAlert.created_at >= today, WeatherAlert.created_at < tomorrow)
        .scalar()
    ) or 0

    alert_by_level = {}
    for row in (
        db.query(WeatherAlert.level, func.count(WeatherAlert.id))
        .filter(WeatherAlert.created_at >= today, WeatherAlert.created_at < tomorrow)
        .group_by(WeatherAlert.level)
        .all()
    ):
        alert_by_level[row[0]] = row[1]

    recent_alerts = []
    for a in (
        db.query(WeatherAlert)
        .order_by(WeatherAlert.created_at.desc())
        .limit(5)
        .all()
    ):
        recent_alerts.append({
            "id": a.id,
            "personnel_id": a.personnel_id,
            "level": a.level,
            "message": a.message,
            "temperature_change": a.temperature_change,
            "weather_change": a.weather_change,
            "sent_sms": a.sent_sms,
            "created_at": a.created_at.isoformat(),
        })

    cities_weather = []
    subq = (
        db.query(
            LocationReport.personnel_id,
            func.max(LocationReport.created_at).label("max_ts"),
        )
        .group_by(LocationReport.personnel_id)
        .subquery()
    )
    checked_in_cities = (
        db.query(LocationReport.city, LocationReport.weather_info)
        .join(Personnel, LocationReport.personnel_id == Personnel.id)
        .join(subq, (LocationReport.personnel_id == subq.c.personnel_id) & (LocationReport.created_at == subq.c.max_ts))
        .filter(Personnel.is_checked_in == True)
        .all()
    )
    seen = set()
    for city, wi in checked_in_cities:
        if city and city not in seen:
            seen.add(city)
            cities_weather.append({"city": city, "weather": wi})

    last_wu = get_last_update_time()

    latest_eq = (
        db.query(EarthquakeEvent)
        .order_by(EarthquakeEvent.origin_time.desc())
        .first()
    )
    latest_earthquake = None
    if latest_eq:
        latest_earthquake = {
            "magnitude": latest_eq.magnitude,
            "location": latest_eq.hypo_center,
            "depth": latest_eq.depth,
            "time": latest_eq.origin_time.isoformat(),
        }

    today_eq_alerts = (
        db.query(func.count(WeatherAlert.id))
        .filter(WeatherAlert.alert_type == "earthquake",
                WeatherAlert.created_at >= today,
                WeatherAlert.created_at < tomorrow)
        .scalar()
    ) or 0

    return {
        "total_personnel": total_personnel,
        "checked_in_count": checked_in_count,
        "total_vehicles": total_vehicles,
        "reporting_vehicles": reporting_vehicles,
        "today_alerts": today_alerts,
        "today_eq_alerts": today_eq_alerts,
        "alert_by_level": alert_by_level,
        "cities_weather": cities_weather,
        "recent_alerts": recent_alerts,
        "last_weather_update": last_wu,
        "latest_earthquake": latest_earthquake,
    }
