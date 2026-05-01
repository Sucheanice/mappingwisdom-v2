from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models import Personnel, LocationReport
from app.schemas import PersonnelCreate, PersonnelResponse, PersonnelWithWeather

router = APIRouter(prefix="/personnel", tags=["personnel"])


@router.get("", response_model=list[PersonnelResponse])
def list_personnel(db: Session = Depends(get_db)):
    return db.query(Personnel).order_by(Personnel.id).all()


@router.post("", response_model=PersonnelResponse)
def create_personnel(data: PersonnelCreate, db: Session = Depends(get_db)):
    p = Personnel(**data.model_dump())
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@router.put("/{personnel_id}", response_model=PersonnelResponse)
def update_personnel(personnel_id: int, data: PersonnelCreate, db: Session = Depends(get_db)):
    p = db.query(Personnel).filter(Personnel.id == personnel_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="人员不存在")
    for key, val in data.model_dump().items():
        setattr(p, key, val)
    db.commit()
    db.refresh(p)
    return p


@router.delete("/{personnel_id}")
def delete_personnel(personnel_id: int, db: Session = Depends(get_db)):
    p = db.query(Personnel).filter(Personnel.id == personnel_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="人员不存在")
    db.delete(p)
    db.commit()
    return {"message": "ok"}


@router.get("/with-weather", response_model=list[PersonnelWithWeather])
def list_personnel_with_weather(db: Session = Depends(get_db)):
    personnel_list = db.query(Personnel).order_by(Personnel.id).all()

    subq = (
        db.query(
            LocationReport.personnel_id,
            func.max(LocationReport.created_at).label("max_ts"),
        )
        .group_by(LocationReport.personnel_id)
        .subquery()
    )
    latest_map = {}
    if personnel_list:
        rows = (
            db.query(LocationReport)
            .join(subq, (LocationReport.personnel_id == subq.c.personnel_id) & (LocationReport.created_at == subq.c.max_ts))
            .all()
        )
        latest_map = {r.personnel_id: r for r in rows}

    result = []
    for p in personnel_list:
        pw = PersonnelWithWeather(
            id=p.id, name=p.name, phone=p.phone, avatar=p.avatar,
            is_checked_in=p.is_checked_in, created_at=p.created_at,
        )
        if p.is_checked_in:
            latest = latest_map.get(p.id)
            if latest:
                pw.latest_city = latest.city
                pw.weather_info = latest.weather_info
        result.append(pw)
    return result
