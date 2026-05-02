"""导入中国地震台网历史数据（最新地震.xls）到 earthquake_events 表"""
import os
import sys
from datetime import datetime, timedelta
from sqlalchemy.exc import IntegrityError
import xlrd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.database import SessionLocal, init_db
from app.models import EarthquakeEvent

_PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_xls_files = [f for f in os.listdir(_PROJECT_DIR) if f.endswith(".xls") or f.endswith(".xlsx")]
if not _xls_files:
    raise FileNotFoundError(f"未找到 XLS/XLSX 文件: {_PROJECT_DIR}")
XLS_PATH = os.path.join(_PROJECT_DIR, _xls_files[0])

EXCEL_EPOCH = datetime(1899, 12, 30)


def excel_serial_to_datetime(serial: float) -> datetime:
    return EXCEL_EPOCH + timedelta(days=serial)


def estimate_intensity(magnitude: float) -> float:
    if magnitude < 2:
        return 1.5
    if magnitude < 3:
        return 3.0
    if magnitude < 4:
        return 4.5
    if magnitude < 5:
        return 6.0
    if magnitude < 6:
        return 7.0
    if magnitude < 7:
        return 8.0
    return 9.0


def import_xls():
    if not os.path.exists(XLS_PATH):
        print(f"文件不存在: {XLS_PATH}")
        return

    init_db()

    wb = xlrd.open_workbook(XLS_PATH, encoding_override="gbk")
    sh = wb.sheet_by_index(0)
    total = sh.nrows - 1
    print(f"开始导入 {total} 条地震记录...")

    db = SessionLocal()
    inserted = 0
    skipped = 0
    batch: list[EarthquakeEvent] = []

    for r in range(1, sh.nrows):
        row_idx = int(sh.cell_value(r, 0))
        serial = sh.cell_value(r, 1)
        lng = float(sh.cell_value(r, 2))
        lat = float(sh.cell_value(r, 3))
        depth = int(sh.cell_value(r, 4))
        magnitude = float(sh.cell_value(r, 5))
        location = str(sh.cell_value(r, 6)).strip()

        try:
            origin_time = excel_serial_to_datetime(float(serial))
        except Exception:
            skipped += 1
            continue

        event_id = f"CENC_{row_idx:05d}"
        intensity = estimate_intensity(magnitude)

        batch.append(EarthquakeEvent(
            event_id=event_id,
            origin_time=origin_time,
            report_time=origin_time,
            hypo_center=location,
            latitude=lat,
            longitude=lng,
            magnitude=magnitude,
            depth=depth,
            max_intensity=intensity,
            source="CENC",
        ))

        if len(batch) >= 500:
            inserted += _commit_batch(db, batch)
            batch = []
            print(f"  进度: {r}/{total} ({r*100//total}%)")

    if batch:
        inserted += _commit_batch(db, batch)

    db.close()
    print(f"导入完成: 成功 {inserted} 条, 跳过 {skipped} 条")


def _commit_batch(db, batch: list[EarthquakeEvent]) -> int:
    count = 0
    for eq in batch:
        try:
            db.add(eq)
            db.flush()
        except IntegrityError:
            db.rollback()
            continue
        try:
            db.commit()
            count += 1
        except Exception:
            db.rollback()
    return count


if __name__ == "__main__":
    import_xls()
