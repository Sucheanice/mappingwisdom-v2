from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import WeatherAlert
from app.schemas import WeatherAlertResponse

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=list[WeatherAlertResponse])
def list_alerts(limit: int = 50, db: Session = Depends(get_db)):
    return db.query(WeatherAlert).order_by(WeatherAlert.created_at.desc()).limit(limit).all()
