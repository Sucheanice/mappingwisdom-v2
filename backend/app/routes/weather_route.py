import time
import httpx
import logging
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import WeatherRecord
from app.services.weather import get_forecast
from app.services.weather_record import update_all_weather, get_last_update_time

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/weather", tags=["weather"])

_rainviewer_cache = {"data": None, "ts": 0}
_RAINVIEWER_CACHE_TTL = 300


@router.post("/update")
async def manual_update():
    return await update_all_weather()


@router.get("/last-update")
async def last_update():
    ts = get_last_update_time()
    return {"last_update": ts}


@router.get("/rainviewer/metadata")
async def rainviewer_metadata():
    now = time.time()
    if _rainviewer_cache["data"] and now - _rainviewer_cache["ts"] < _RAINVIEWER_CACHE_TTL:
        return _rainviewer_cache["data"]

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get("https://api.rainviewer.com/public/weather-maps.json")
            resp.raise_for_status()
            data = resp.json()
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="RainViewer API 请求超时")
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=502, detail=f"RainViewer API 返回错误: {e.response.status_code}")
    except httpx.RequestError as e:
        logger.warning("RainViewer API 不可达: %s", e)
        raise HTTPException(status_code=502, detail="RainViewer API 当前不可达，请稍后重试")
    except ValueError:
        raise HTTPException(status_code=502, detail="RainViewer API 返回格式异常")

    if not isinstance(data, dict) or "radar" not in data:
        raise HTTPException(status_code=502, detail="RainViewer API 返回数据不完整")

    _rainviewer_cache["data"] = data
    _rainviewer_cache["ts"] = now
    return data


@router.get("/rainviewer/frames")
async def rainviewer_frames():
    now = time.time()
    if _rainviewer_cache["data"] and now - _rainviewer_cache["ts"] < _RAINVIEWER_CACHE_TTL:
        data = _rainviewer_cache["data"]
    else:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get("https://api.rainviewer.com/public/weather-maps.json")
                resp.raise_for_status()
                data = resp.json()
        except httpx.TimeoutException:
            raise HTTPException(status_code=504, detail="RainViewer API 请求超时")
        except httpx.HTTPStatusError as e:
            raise HTTPException(status_code=502, detail=f"RainViewer API 返回错误: {e.response.status_code}")
        except httpx.RequestError as e:
            logger.warning("RainViewer API 不可达: %s", e)
            raise HTTPException(status_code=502, detail="RainViewer API 当前不可达，请稍后重试")
        _rainviewer_cache["data"] = data
        _rainviewer_cache["ts"] = now

    host = data.get("host", "")
    radar = data.get("radar", {})
    frames = []
    for f in radar.get("past", []):
        frames.append({"path": f["path"], "time": f["time"], "type": "past"})
    for f in radar.get("nowcast", []):
        frames.append({"path": f["path"], "time": f["time"], "type": "nowcast"})
    return {"host": host, "frames": frames, "count": len(frames)}


@router.get("/forecast")
async def weather_forecast(city: str = Query(...), db: Session = Depends(get_db)):
    record = (
        db.query(WeatherRecord)
        .filter(WeatherRecord.city == city, WeatherRecord.forecast.isnot(None))
        .order_by(WeatherRecord.fetched_at.desc())
        .first()
    )
    if record and record.forecast:
        return {"city": city, "forecast": record.forecast}
    forecast = await get_forecast(city)
    if forecast:
        return {"city": city, "forecast": forecast}
    raise HTTPException(status_code=404, detail=f"城市 {city} 暂无预报数据")
