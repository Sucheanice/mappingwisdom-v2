import sys, os, asyncio, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.database import init_db, SessionLocal
from app.models import Personnel, LocationReport
from app.services.weather import geocode, get_weather

PERSONNEL_DATA = [
    ("张伟", "13800001111", "北京市朝阳区国贸"),
    ("李娜", "13900002222", "上海市浦东新区陆家嘴"),
    ("王强", "13600003333", "成都市锦江区春熙路"),
    ("赵敏", "13500004444", "广州市天河区珠江新城"),
    ("孙磊", "13700005555", "武汉市武昌区光谷"),
]


async def seed():
    init_db()
    db = SessionLocal()
    try:
        if db.query(Personnel).count() > 0:
            print("人员数据已存在，跳过种子。使用 --reset 参数强制重新生成。")
            return

        locations_total = 0
        for name, phone, address in PERSONNEL_DATA:
            p = Personnel(name=name, phone=phone)
            db.add(p)
            db.flush()

            geo = await geocode(address)
            if geo:
                city = geo.get("city", "").strip()
                report = LocationReport(
                    personnel_id=p.id,
                    address=geo.get("address", address),
                    latitude=geo["latitude"],
                    longitude=geo["longitude"],
                    city=city or "未知",
                )
                if city and city != "[]":
                    weather = await get_weather(city)
                    if weather:
                        report.weather_info = weather
                db.add(report)
                locations_total += 1
                w = "有天气" if report.weather_info else "无天气"
                print(f"  {name} ({phone}) → {report.city} [{w}]")

        db.commit()
        print(f"种子数据创建完成: {len(PERSONNEL_DATA)} 人, {locations_total} 个位置")

        # 随机设置 3/5 人员为已签到
        all_p = db.query(Personnel).all()
        checked = random.sample(all_p, min(3, len(all_p)))
        for p in checked:
            p.is_checked_in = True
        unchecked = [p for p in all_p if p not in checked]
        for p in unchecked:
            p.is_checked_in = False
        db.commit()
        print(f"签到状态: {len(checked)} 人已签到, {len(unchecked)} 人未签到")

    finally:
        db.close()


if __name__ == "__main__":
    if "--reset" in sys.argv:
        print("重置人员数据...")
        init_db()
        db = SessionLocal()
        try:
            db.query(LocationReport).delete()
            db.query(Personnel).delete()
            db.commit()
            print("旧数据已清除")
        finally:
            db.close()
    elif "--migrate" in sys.argv:
        print("迁移模式: 更新已有人员的签到状态...")
        init_db()
        db = SessionLocal()
        try:
            all_p = db.query(Personnel).all()
            if not all_p:
                print("无人员数据，请先运行种子数据")
                db.close()
                sys.exit(0)
            checked = random.sample(all_p, min(3, len(all_p)))
            checked_ids = {p.id for p in checked}
            for p in all_p:
                p.is_checked_in = p.id in checked_ids
            db.commit()
            names = [p.name for p in checked]
            print(f"签到状态已更新: 已签到 → {names}")
        finally:
            db.close()
        print("迁移完成")
        sys.exit(0)
    asyncio.run(seed())
