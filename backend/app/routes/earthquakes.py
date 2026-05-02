from datetime import date
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models import EarthquakeEvent
from app.services.earthquake_monitor import simulate_earthquake

router = APIRouter(prefix="/earthquakes", tags=["earthquakes"])


@router.get("")
def list_earthquakes(
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    mag_min: float | None = Query(None),
    mag_max: float | None = Query(None),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    keyword: str | None = Query(None),
    sort: str = Query("time_desc"),
):
    q = db.query(EarthquakeEvent)

    if mag_min is not None:
        q = q.filter(EarthquakeEvent.magnitude >= mag_min)
    if mag_max is not None:
        q = q.filter(EarthquakeEvent.magnitude <= mag_max)
    if date_from:
        q = q.filter(EarthquakeEvent.origin_time >= date_from)
    if date_to:
        q = q.filter(EarthquakeEvent.origin_time < date_to)
    if keyword:
        q = q.filter(EarthquakeEvent.hypo_center.contains(keyword))

    sort_map = {
        "time_desc": EarthquakeEvent.origin_time.desc(),
        "time_asc": EarthquakeEvent.origin_time.asc(),
        "mag_desc": EarthquakeEvent.magnitude.desc(),
        "mag_asc": EarthquakeEvent.magnitude.asc(),
    }
    q = q.order_by(sort_map.get(sort, EarthquakeEvent.origin_time.desc()))

    total = q.count()
    items = q.offset((page - 1) * page_size).limit(page_size).all()

    return {
        "items": [
            {
                "id": e.id,
                "event_id": e.event_id,
                "origin_time": e.origin_time.isoformat(),
                "report_time": e.report_time.isoformat() if e.report_time else None,
                "hypo_center": e.hypo_center,
                "latitude": e.latitude,
                "longitude": e.longitude,
                "magnitude": e.magnitude,
                "depth": e.depth,
                "max_intensity": e.max_intensity,
                "source": e.source,
            }
            for e in items
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/stats")
def earthquake_stats(db: Session = Depends(get_db)):
    total = db.query(func.count(EarthquakeEvent.id)).scalar() or 0

    mag_buckets = {}
    for row in (
        db.query(EarthquakeEvent.magnitude, func.count(EarthquakeEvent.id))
        .group_by(EarthquakeEvent.magnitude)
        .order_by(EarthquakeEvent.magnitude)
        .all()
    ):
        bucket = int(row[0])
        key = f"M{bucket}"
        mag_buckets[key] = mag_buckets.get(key, 0) + row[1]

    magnitude_dist = [
        {"range": r, "count": c}
        for r, c in sorted(mag_buckets.items(), key=lambda x: x[0])
    ]

    max_eq = (
        db.query(EarthquakeEvent)
        .order_by(EarthquakeEvent.magnitude.desc())
        .first()
    )
    latest = (
        db.query(EarthquakeEvent)
        .order_by(EarthquakeEvent.origin_time.desc())
        .first()
    )

    top_regions = (
        db.query(EarthquakeEvent.hypo_center, func.count(EarthquakeEvent.id).label("cnt"))
        .group_by(EarthquakeEvent.hypo_center)
        .order_by(func.count(EarthquakeEvent.id).desc())
        .limit(10)
        .all()
    )

    return {
        "total": total,
        "max_magnitude": {
            "magnitude": max_eq.magnitude,
            "location": max_eq.hypo_center,
            "time": max_eq.origin_time.isoformat(),
        } if max_eq else None,
        "latest": {
            "id": latest.id,
            "magnitude": latest.magnitude,
            "location": latest.hypo_center,
            "time": latest.origin_time.isoformat(),
        } if latest else None,
        "magnitude_distribution": magnitude_dist,
        "top_regions": [{"region": r, "count": c} for r, c in top_regions],
    }


class SimulateRequest(BaseModel):
    Magnitude: str
    HypoCenter: str
    Latitude: str
    Longitude: str
    Depth: str
    EventID: str = ""


@router.post("/simulate")
async def simulate_quake(req: SimulateRequest):
    data = {
        "Magnitude": req.Magnitude,
        "HypoCenter": req.HypoCenter,
        "Latitude": req.Latitude,
        "Longitude": req.Longitude,
        "Depth": req.Depth,
        "EventID": req.EventID or f"SIM_FRONTEND",
    }
    result = await simulate_earthquake(data)
    return result
