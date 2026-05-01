from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Vehicle, VehicleTrack

router = APIRouter(prefix="/vehicles", tags=["vehicles"])


@router.get("")
def list_vehicles(db: Session = Depends(get_db)):
    vehicles = db.query(Vehicle).order_by(Vehicle.id).all()
    return [
        {
            "id": v.id,
            "plate": v.plate,
            "vehicle_type": v.vehicle_type,
            "driver_name": v.driver_name,
            "driver_phone": v.driver_phone,
            "is_reporting": v.is_reporting,
        }
        for v in vehicles
    ]


@router.get("/{vehicle_id}/track")
def get_track(vehicle_id: int, days: int = Query(3, ge=1, le=30), db: Session = Depends(get_db)):
    vehicle = db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
    if not vehicle:
        return {"track": [], "vehicle": None}

    since = datetime.now() - timedelta(days=days)
    tracks = (
        db.query(VehicleTrack)
        .filter(
            VehicleTrack.vehicle_id == vehicle_id,
            VehicleTrack.recorded_at >= since,
        )
        .order_by(VehicleTrack.recorded_at.asc())
        .all()
    )

    return {
        "vehicle": {
            "id": vehicle.id,
            "plate": vehicle.plate,
            "vehicle_type": vehicle.vehicle_type,
            "driver_name": vehicle.driver_name,
            "driver_phone": vehicle.driver_phone,
        },
        "track": [
            {
                "latitude": t.latitude,
                "longitude": t.longitude,
                "recorded_at": t.recorded_at.isoformat(),
            }
            for t in tracks
        ],
        "count": len(tracks),
    }
