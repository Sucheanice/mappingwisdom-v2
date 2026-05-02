from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models import WeatherAlert, Personnel
from app.schemas import PaginatedAlertsResponse

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=PaginatedAlertsResponse)
def list_alerts(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
):
    total = db.query(func.count(WeatherAlert.id)).scalar()
    rows = (
        db.query(WeatherAlert, Personnel.name)
        .outerjoin(Personnel, WeatherAlert.personnel_id == Personnel.id)
        .order_by(WeatherAlert.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    items = []
    for alert, name in rows:
        item = {
            "id": alert.id,
            "personnel_id": alert.personnel_id,
            "personnel_name": name or "",
            "location_report_id": alert.location_report_id,
            "alert_type": alert.alert_type,
            "earthquake_event_id": alert.earthquake_event_id,
            "level": alert.level,
            "temperature_change": alert.temperature_change,
            "weather_change": alert.weather_change,
            "message": alert.message,
            "sent_sms": alert.sent_sms,
            "created_at": alert.created_at,
        }
        items.append(item)
    return {"items": items, "total": total, "page": page, "page_size": page_size}
