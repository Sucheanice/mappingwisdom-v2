from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Personnel, LocationReport
from app.schemas import LocationReportCreate, LocationReportResponse, ManualWeatherCheck
from app.services.weather import geocode, get_weather
from app.services.weather_record import check_personnel_weather

router = APIRouter(prefix="/locations", tags=["locations"])


@router.get("", response_model=list[LocationReportResponse])
def list_locations(personnel_id: int | None = None, db: Session = Depends(get_db)):
    q = db.query(LocationReport).options(joinedload(LocationReport.personnel))
    if personnel_id:
        q = q.filter(LocationReport.personnel_id == personnel_id)
    return q.order_by(LocationReport.created_at.desc()).limit(100).all()


@router.post("", response_model=LocationReportResponse)
async def create_location(data: LocationReportCreate, db: Session = Depends(get_db)):
    personnel = db.query(Personnel).filter(Personnel.id == data.personnel_id).first()
    if not personnel:
        raise HTTPException(status_code=404, detail="人员不存在")

    geo = await geocode(data.address)
    if not geo:
        raise HTTPException(status_code=400, detail="地址解析失败，请检查地址")

    city = (geo.get("city") or "").strip()

    report = LocationReport(
        personnel_id=data.personnel_id,
        address=geo["address"],
        latitude=geo["latitude"],
        longitude=geo["longitude"],
        city=city or "未知",
    )

    if city and city != "[]":
        weather = await get_weather(city)
        if weather:
            report.weather_info = weather

    db.add(report)
    db.commit()
    db.refresh(report)
    db.refresh(report, attribute_names=["personnel"])
    return report


@router.get("/weather")
async def check_weather(personnel_id: int):
    result = await check_personnel_weather(personnel_id)
    return result


@router.delete("/{location_id}")
def delete_location(location_id: int, db: Session = Depends(get_db)):
    r = db.query(LocationReport).filter(LocationReport.id == location_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="记录不存在")
    db.delete(r)
    db.commit()
    return {"message": "ok"}
