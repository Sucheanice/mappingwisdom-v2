import httpx
import logging
import asyncio
from app.config import settings

logger = logging.getLogger(__name__)

AMAP_GEOCODE_URL = "https://restapi.amap.com/v3/geocode/geo"
AMAP_REGEO_URL = "https://restapi.amap.com/v3/geocode/regeo"
AMAP_WEATHER_URL = "https://restapi.amap.com/v3/weather/weatherInfo"

_TIMEOUT = httpx.Timeout(10.0, connect=5.0)

_city_id_cache: dict[str, str] = {}
_CITY_CACHE_MAX = 500

# ── API Key 轮询 ─────────────────────────────────────────────────────
_current_key_index: int = 0
_key_lock = asyncio.Lock()


async def _get_next_amap_key() -> str | None:
    """获取下一个可用的高德API Key（轮询）"""
    global _current_key_index
    keys = settings.amap_api_key_list
    if not keys:
        return None
    async with _key_lock:
        key = keys[_current_key_index]
        _current_key_index = (_current_key_index + 1) % len(keys)
        return key


def _reset_key_index():
    """重置Key索引到第一个（可选：可根据成功率调整）"""
    global _current_key_index
    _current_key_index = 0


# ── QWeather (fallback) ──────────────────────────────────────────────

async def _lookup_city_id_qweather(city: str) -> str | None:
    if city in _city_id_cache:
        return _city_id_cache[city]
    qw_host = settings.qweather_api_host
    if not qw_host or not settings.qweather_api_key:
        return None
    url = f"https://{qw_host}/geo/v2/city/lookup"
    params = {"location": city, "key": settings.qweather_api_key}
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(url, params=params)
            data = resp.json()
    except Exception as e:
        logger.warning("QWeather 城市查询失败 (%s): %s", city, e)
        return None
    if data.get("code") == "200" and data.get("location"):
        cid = data["location"][0]["id"]
        if len(_city_id_cache) >= _CITY_CACHE_MAX:
            _city_id_cache.pop(next(iter(_city_id_cache)))
        _city_id_cache[city] = cid
        return cid
    return None


async def _get_weather_qweather(city: str) -> dict | None:
    qw_host = settings.qweather_api_host
    if not qw_host or not settings.qweather_api_key:
        return None
    cid = await _lookup_city_id_qweather(city)
    if not cid:
        return None
    url = f"https://{qw_host}/v7/weather/now"
    params = {"location": cid, "key": settings.qweather_api_key}
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(url, params=params)
            data = resp.json()
    except Exception as e:
        logger.warning("QWeather 实时天气失败 (%s): %s", city, e)
        return None
    if data.get("code") != "200" or not data.get("now"):
        return None
    now = data["now"]
    wind_dir = now.get("windDir", "")
    return {
        "city": city,
        "weather": now.get("text", ""),
        "temperature": now.get("temp", ""),
        "feelsLike": now.get("feelsLike", ""),
        "winddirection": wind_dir.replace("风", "") if wind_dir else "",
        "windpower": now.get("windScale", ""),
        "humidity": now.get("humidity", ""),
        "visibility": now.get("vis", ""),
        "pressure": now.get("pressure", ""),
        "reporttime": now.get("obsTime", ""),
        "icon": now.get("icon", ""),
        "source": "qweather",
    }


async def _get_forecast_qweather(city: str) -> list[dict] | None:
    qw_host = settings.qweather_api_host
    if not qw_host or not settings.qweather_api_key:
        return None
    cid = await _lookup_city_id_qweather(city)
    if not cid:
        return None
    url = f"https://{qw_host}/v7/weather/7d"
    params = {"location": cid, "key": settings.qweather_api_key}
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(url, params=params)
            data = resp.json()
    except Exception as e:
        logger.warning("QWeather 预报失败 (%s): %s", city, e)
        return None
    if data.get("code") != "200" or not data.get("daily"):
        return None
    return [
        {
            "date": d["fxDate"],
            "dayweather": d.get("textDay", ""),
            "nightweather": d.get("textNight", ""),
            "daytemp": d.get("tempMax", ""),
            "nighttemp": d.get("tempMin", ""),
            "daywind": d.get("windDirDay", ""),
            "nightwind": d.get("windDirNight", ""),
            "daypower": d.get("windScaleDay", ""),
            "nightpower": d.get("windScaleNight", ""),
            "humidity": d.get("humidity", ""),
            "sunrise": d.get("sunrise", ""),
            "sunset": d.get("sunset", ""),
            "precip": d.get("precip", ""),
            "uvIndex": d.get("uvIndex", ""),
            "vis": d.get("vis", ""),
        }
        for d in data["daily"]
    ]


# ── Amap (primary) ───────────────────────────────────────────────────

async def _get_weather_amap(city: str) -> dict | None:
    key = await _get_next_amap_key()
    if not key:
        return None
    params = {"key": key, "city": city, "extensions": "base"}
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(AMAP_WEATHER_URL, params=params)
            data = resp.json()
    except Exception as e:
        logger.warning("高德实时天气请求失败 (%s): %s", city, e)
        return None
    if data.get("status") != "1":
        logger.warning("高德实时天气失败 [%s]: %s - %s", city, data.get("infocode", "?"), data.get("info", "?"))
        return None
    if not data.get("lives"):
        return None
    live = data["lives"][0]
    return {
        "city": live.get("city", city),
        "weather": live.get("weather", ""),
        "temperature": live.get("temperature", ""),
        "feelsLike": "",
        "winddirection": live.get("winddirection", ""),
        "windpower": live.get("windpower", ""),
        "humidity": live.get("humidity", ""),
        "visibility": "",
        "pressure": "",
        "reporttime": live.get("reporttime", ""),
        "icon": "",
        "source": "amap",
    }


async def _get_forecast_amap(city: str) -> list[dict] | None:
    key = await _get_next_amap_key()
    if not key:
        return None
    params = {"key": key, "city": city, "extensions": "all"}
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(AMAP_WEATHER_URL, params=params)
            data = resp.json()
    except Exception as e:
        logger.warning("高德预报请求失败 (%s): %s", city, e)
        return None
    if data.get("status") != "1":
        logger.warning("高德预报失败 [%s]: %s - %s", city, data.get("infocode", "?"), data.get("info", "?"))
        return None
    if not data.get("forecasts"):
        return None
    return [
        {
            "date": d["date"],
            "dayweather": d.get("dayweather", ""),
            "nightweather": d.get("nightweather", ""),
            "daytemp": d.get("daytemp", ""),
            "nighttemp": d.get("nighttemp", ""),
            "daywind": d.get("daywind", ""),
            "nightwind": d.get("nightwind", ""),
            "daypower": d.get("daypower", ""),
            "nightpower": d.get("nightpower", ""),
            "humidity": "",
            "sunrise": "",
            "sunset": "",
            "precip": "",
            "uvIndex": "",
            "vis": "",
        }
        for d in data["forecasts"][0]["casts"]
    ]


# ── Geocode (Amap) ───────────────────────────────────────────────────

async def reverse_geocode(lng: float, lat: float) -> str | None:
    key = await _get_next_amap_key()
    if not key:
        return None
    params = {
        "key": key,
        "location": f"{lng},{lat}",
        "extensions": "base",
    }
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(AMAP_REGEO_URL, params=params)
            data = resp.json()
    except Exception as e:
        logger.warning("逆地理编码失败 (%.4f,%.4f): %s", lng, lat, e)
        return None
    if data.get("status") != "1" or not data.get("regeocode"):
        return None
    addr = data["regeocode"].get("addressComponent", {})
    city = addr.get("city", "") or addr.get("province", "")
    return city or None


async def geocode(address: str) -> dict | None:
    key = await _get_next_amap_key()
    if not key:
        return None
    params = {"key": key, "address": address}
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(AMAP_GEOCODE_URL, params=params)
            data = resp.json()
    except Exception as e:
        logger.warning("地理编码失败 (%s): %s", address, e)
        return None
    if data.get("status") != "1" or not data.get("geocodes"):
        return None
    geo = data["geocodes"][0]
    location = geo["location"].split(",")
    return {
        "longitude": float(location[0]),
        "latitude": float(location[1]),
        "city": geo.get("city", ""),
        "address": geo.get("formatted_address", address),
    }


# ── Combined (Amap primary → QWeather fallback) ──────────────────────

async def get_weather(city: str) -> dict | None:
    result = await _get_weather_amap(city)
    if result:
        return result
    logger.info("高德天气未获取到 %s，降级到和风", city)
    return await _get_weather_qweather(city)


async def get_forecast(city: str) -> list[dict] | None:
    result = await _get_forecast_amap(city)
    if result:
        return result
    logger.info("高德预报未获取到 %s，降级到和风", city)
    return await _get_forecast_qweather(city)
