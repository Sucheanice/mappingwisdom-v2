from fastapi import APIRouter
from pydantic_settings import BaseSettings
from app.services.monitor import (
    get_auto_monitor, set_auto_monitor,
    get_monitor_interval, set_monitor_interval,
)

router = APIRouter(prefix="/settings", tags=["settings"])


class MonitorSettings(BaseSettings):
    enable_auto_monitor: bool | None = None
    weather_monitor_interval: int | None = None


@router.get("/monitor")
def get_monitor_settings():
    return {
        "enable_auto_monitor": get_auto_monitor(),
        "weather_monitor_interval": get_monitor_interval(),
    }


@router.put("/monitor")
def update_monitor_settings(data: MonitorSettings):
    if data.enable_auto_monitor is not None:
        set_auto_monitor(data.enable_auto_monitor)
    if data.weather_monitor_interval is not None:
        if data.weather_monitor_interval < 60:
            return {"error": "间隔不能小于60秒"}
        set_monitor_interval(data.weather_monitor_interval)

    return {
        "enable_auto_monitor": get_auto_monitor(),
        "weather_monitor_interval": get_monitor_interval(),
    }
