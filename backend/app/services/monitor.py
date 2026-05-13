import asyncio
import logging

from app.config import settings

logger = logging.getLogger(__name__)

EXTREME_KEYWORDS = ["暴雨", "暴雪", "沙尘暴", "台风", "冰雹", "大雾", "霾", "冻雨", "雷暴", "大风", "浮尘", "扬沙"]
SEVERE_KEYWORDS = ["大雨", "中雪", "大雪", "小雪", "雨夹雪", "阵雨", "雷阵雨"]

alert_callbacks: list = []
_alert_lock = asyncio.Lock()

# 运行时可变的监控设置
_auto_monitor_enabled = settings.enable_auto_monitor
_monitor_interval = settings.weather_monitor_interval


def get_auto_monitor() -> bool:
    return _auto_monitor_enabled


def set_auto_monitor(enabled: bool):
    global _auto_monitor_enabled
    _auto_monitor_enabled = enabled


def get_monitor_interval() -> int:
    return _monitor_interval


def set_monitor_interval(interval: int):
    global _monitor_interval
    _monitor_interval = interval


def on_alert(callback):
    alert_callbacks.append(callback)


async def _broadcast_alert(alert: dict):
    async with _alert_lock:
        cbs = alert_callbacks.copy()
    for cb in cbs:
        try:
            await cb(alert)
        except Exception:
            logger.exception("Alert callback error")


def _detect_anomaly(old_weather: dict, new_weather: dict) -> dict | None:
    if not old_weather or not new_weather:
        return None

    try:
        old_temp = float(old_weather.get("temperature", 0))
        new_temp = float(new_weather.get("temperature", 0))
    except (ValueError, TypeError):
        return None

    old_desc = old_weather.get("weather", "")
    new_desc = new_weather.get("weather", "")
    wind_power = new_weather.get("windpower", "")

    level = None
    message = ""

    try:
        wp = int(float(wind_power)) if wind_power else 0
    except (ValueError, TypeError):
        wp = 0

    for kw in EXTREME_KEYWORDS:
        if kw in new_desc:
            level = "extreme"
            message = f"检测到极端天气: {new_desc}"
            break

    if not level and wp >= 8:
        level = "extreme"
        message = f"检测到大风天气: 风力{wind_power}级"
    elif not level and wp >= 6:
        level = "severe"
        message = f"检测到较强风力: {new_desc} 风力{wind_power}级"

    if not level and new_temp > 40:
        level = "extreme"
        message = f"检测到极端高温: {new_temp}°C"
    elif not level and new_temp < -20:
        level = "extreme"
        message = f"检测到极端低温: {new_temp}°C"

    temp_diff = abs(new_temp - old_temp)
    if not level and temp_diff >= 20:
        level = "extreme"
        message = f"温度剧烈变化: {old_temp}°C → {new_temp}°C (变化{temp_diff:.0f}°C)"
    elif not level and temp_diff >= 15:
        level = "severe"
        message = f"温度显著变化: {old_temp}°C → {new_temp}°C (变化{temp_diff:.0f}°C)"
    elif not level and temp_diff >= 10:
        level = "normal"
        message = f"温度变化: {old_temp}°C → {new_temp}°C (变化{temp_diff:.0f}°C)"

    if not level:
        old_is_bad = any(kw in old_desc for kw in EXTREME_KEYWORDS + SEVERE_KEYWORDS)
        new_is_bad = any(kw in new_desc for kw in SEVERE_KEYWORDS)
        if not old_is_bad and new_is_bad:
            level = "severe"
            message = f"天气转坏: {old_desc} → {new_desc}"

    if not level:
        return None

    return {
        "level": level,
        "temperature_change": f"{old_temp}°C → {new_temp}°C",
        "weather_change": f"{old_desc} → {new_desc}",
        "message": message,
    }


async def start_monitor():
    if not get_auto_monitor():
        logger.info("自动天气监控已禁用 (ENABLE_AUTO_MONITOR=false)")
        return
    from app.services.weather_record import update_all_weather
    failures = 0
    while True:
        if not get_auto_monitor():
            logger.info("自动监控已暂停，等待重新启用...")
            while not get_auto_monitor():
                await asyncio.sleep(5)
            logger.info("自动监控已重新启用")
            failures = 0
        try:
            result = await update_all_weather()
            failures = 0
            logger.info("自动监控: 检查%d城市, 产生%d条告警",
                        result.get("cities_checked", 0),
                        result.get("alerts_generated", 0))
        except Exception as e:
            failures += 1
            if failures % 10 == 0:
                logger.warning("自动监控异常(累计%d次): %s", failures, e)
        await asyncio.sleep(get_monitor_interval())
