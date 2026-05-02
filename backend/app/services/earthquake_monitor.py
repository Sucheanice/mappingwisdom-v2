import asyncio
import logging
from datetime import datetime

import httpx
from sqlalchemy import func

from app.database import SessionLocal
from app.models import EarthquakeEvent, WeatherAlert, Personnel, LocationReport
from app.services.sms import send_sms
from app.services.weather import reverse_geocode

logger = logging.getLogger(__name__)

WOLFX_API_URL = "https://api.wolfx.jp/cenc_eew.json"
WOLFX_POLL_SECONDS = 30

_broadcast_cb = None


def set_broadcast(cb):
    global _broadcast_cb
    _broadcast_cb = cb


async def _broadcast(event: dict):
    if _broadcast_cb:
        await _broadcast_cb({"type": "earthquake", "data": event})


def _intensity(mag: float) -> float:
    if mag < 2:
        return 1.5
    if mag < 3:
        return 3.0
    if mag < 4:
        return 4.5
    if mag < 5:
        return 6.0
    if mag < 6:
        return 7.0
    if mag < 7:
        return 8.0
    return 9.0


def _eq_alert_level(mag: float) -> str:
    if mag >= 7:
        return "extreme"
    if mag >= 6:
        return "severe"
    if mag >= 5:
        return "normal"
    return "info"


def _save_event(data: dict) -> int | None:
    db = SessionLocal()
    try:
        mag = float(data.get("Magnitude", 0))
        eq = EarthquakeEvent(
            event_id=data.get("EventID", ""),
            origin_time=_parse_time(data.get("OriginTime", "")),
            report_time=_parse_time(data.get("ReportTime", "")),
            hypo_center=data.get("HypoCenter", ""),
            latitude=float(data.get("Latitude", 0)),
            longitude=float(data.get("Longitude", 0)),
            magnitude=mag,
            depth=int(data.get("Depth", 0)),
            max_intensity=_intensity(mag),
            source="WOLFX",
        )
        db.add(eq)
        db.flush()

        alert = WeatherAlert(
            alert_type="earthquake",
            earthquake_event_id=eq.id,
            level=_eq_alert_level(mag),
            message=f"M{mag:.1f} {data.get('HypoCenter', '')} (深度{data.get('Depth', 0)}km)",
        )
        db.add(alert)
        db.commit()
        db.refresh(eq)
        return eq.id
    except Exception:
        db.rollback()
        logger.warning(f"地震事件存储失败: {data.get('EventID', '?')}")
        return None
    finally:
        db.close()


def _build_earthquake_chat_msg(data: dict, check: dict) -> str:
    mag = float(data.get("Magnitude", 0))
    loc = data.get("HypoCenter", "")
    depth = data.get("Depth", 0)
    origin_time = data.get("OriginTime", "")
    city = check.get("city", "") or "震中地区"
    names = check.get("names", [])

    time_str = origin_time[:16] if origin_time else ""
    lines = [f"[地震速报] M{mag:.1f} {loc} (深度{depth}km) {time_str}", ""]

    if not city:
        lines.append(f"排查结果：无法解析震中城市，请人工确认。")
    elif not names:
        lines.append(f"排查结果：{city}区域无相关人员。")
    else:
        affected = "、".join(names)
        sms_note = "已自动发送提醒短信" if mag >= 5 else "震级未达短信阈值，未发送短信"
        lines.append(f"排查结果：{affected}位于{city}，{sms_note}。")

    return "\n".join(lines)


def _parse_time(s: str) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


async def _check_personnel_in_quake_area(data: dict) -> dict:
    lat = float(data.get("Latitude", 0))
    lng = float(data.get("Longitude", 0))
    result = {"city": "", "names": [], "phones": []}
    if not lat or not lng:
        return result

    city = await reverse_geocode(lng, lat)
    if not city:
        logger.info(f"地震震中无法解析城市: ({lat}, {lng})")
        return result
    result["city"] = city

    db = SessionLocal()
    try:
        subq = (
            db.query(
                LocationReport.personnel_id,
                func.max(LocationReport.created_at).label("max_time"),
            )
            .group_by(LocationReport.personnel_id)
            .subquery()
        )
        rows = (
            db.query(Personnel.phone, Personnel.name)
            .join(LocationReport, LocationReport.personnel_id == Personnel.id)
            .join(subq, (LocationReport.personnel_id == subq.c.personnel_id)
                  & (LocationReport.created_at == subq.c.max_time))
            .filter(Personnel.is_checked_in == True,
                    LocationReport.city.contains(city) | LocationReport.city.contains(city.replace("市", "")))
            .all()
        )
        result["names"] = [name for _, name in rows]
        result["phones"] = [(phone, name) for phone, name in rows if phone]
    finally:
        db.close()

    return result


async def _send_earthquake_sms(data: dict, check_result: dict):
    mag = float(data.get("Magnitude", 0))
    loc = data.get("HypoCenter", "")
    depth = data.get("Depth", 0)
    for phone, name in check_result["phones"]:
        try:
            content = f"{name}您好，检测到地震(M{mag:.1f} {loc} 深度{depth}km)，请注意安全。"
            ok = await send_sms(phone, content)
            logger.info(f"地震短信 {name}({phone}): {'成功' if ok else '失败'}")
        except Exception:
            logger.warning(f"地震短信发送异常: {name}({phone})")


async def simulate_earthquake(data: dict):
    mag = float(data.get("Magnitude", 0))
    loc = data.get("HypoCenter", "")
    data["EventID"] = data.get("EventID", f"SIM_{datetime.now().strftime('%Y%m%d%H%M%S')}")
    eq_id = _save_event(data)
    data["db_id"] = eq_id
    await _broadcast(data)

    check_result = await _check_personnel_in_quake_area(data)
    chat_msg = _build_earthquake_chat_msg(data, check_result)
    if _broadcast_cb:
        await _broadcast_cb({"type": "earthquake_chat", "text": chat_msg})

    logger.info(f"模拟地震: M{mag} {loc} 人员排查: {len(check_result.get('names', []))}人")
    return {"id": eq_id, "chat_msg": chat_msg, "affected": check_result.get("names", [])}


async def start_earthquake_monitor():
    last_event_id = ""
    while True:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(20.0)) as client:
                resp = await client.get(WOLFX_API_URL)
                if resp.status_code != 200:
                    logger.warning(f"Wolfx API 返回 {resp.status_code}")
                    await asyncio.sleep(WOLFX_POLL_SECONDS)
                    continue

                data = resp.json()
                event_id = data.get("EventID", "")
                if not event_id or event_id == last_event_id:
                    await asyncio.sleep(WOLFX_POLL_SECONDS)
                    continue

                last_event_id = event_id
                mag = data.get("Magnitude", 0)
                loc = data.get("HypoCenter", "")
                if float(mag) >= 3:
                    eq_id = _save_event(data)
                    data["db_id"] = eq_id
                    await _broadcast(data)

                    check_result = await _check_personnel_in_quake_area(data)
                    chat_msg = _build_earthquake_chat_msg(data, check_result)
                    if _broadcast_cb:
                        await _broadcast_cb({"type": "earthquake_chat", "text": chat_msg})

                    if float(mag) >= 5 and check_result["phones"]:
                        await _send_earthquake_sms(data, check_result)

                    logger.info(f"地震事件: M{mag} {loc} [{event_id}] 人员排查: {len(check_result.get('names', []))}人")

        except (httpx.ConnectError, httpx.ReadError, httpx.TimeoutException) as e:
            logger.warning(f"Wolfx API 请求失败: {e}")
        except Exception:
            logger.exception("Wolfx 地震监控异常")
        await asyncio.sleep(WOLFX_POLL_SECONDS)
