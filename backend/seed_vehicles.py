import sys
import os
import asyncio
import random
from datetime import datetime, timedelta

import httpx

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app.config import settings
from app.database import SessionLocal, init_db
from app.models import Vehicle, VehicleTrack

AMAP_KEY = settings.amap_api_key

VEHICLES = [
    ("川A·3K8921", "SUV", "李建国", "13880012345", "北京", 116.397, 39.908),
    ("川A·7G5412", "轿车", "王红梅", "13980123456", "上海", 121.474, 31.230),
    ("川A·2M7634", "皮卡", "张明辉", "13608034567", "广州", 113.264, 23.129),
    ("川A·8F1197", "面包车", "刘志远", "13540784567", "深圳", 114.058, 22.543),
    ("川A·1R2356", "SUV", "陈晓东", "15828056789", "杭州", 120.155, 30.274),
    ("川A·6T9081", "货车", "赵永强", "17761236789", "武汉", 114.305, 30.593),
    ("川A·4B3205", "轿车", "周敏", "15208197890", "西安", 108.940, 34.261),
    ("川A·9H1764", "越野车", "吴良", "18980861234", "重庆", 106.551, 29.563),
    ("川A·5D8102", "客车", "孙涛", "17313145678", "南京", 118.797, 32.058),
    ("川A·0P6397", "轿车", "郑海", "19983216789", "长沙", 112.939, 28.228),
]

CITY_DESTINATIONS = {
    "北京": [(116.458, 39.920), (116.337, 39.907), (116.271, 39.867)],
    "上海": [(121.506, 31.245), (121.434, 31.208), (121.490, 31.280)],
    "广州": [(113.324, 23.119), (113.260, 23.098), (113.387, 23.056)],
    "深圳": [(114.055, 22.548), (114.131, 22.556), (113.902, 22.552)],
    "杭州": [(120.211, 30.210), (120.125, 30.317), (120.189, 30.253)],
    "武汉": [(114.332, 30.519), (114.256, 30.583), (114.424, 30.495)],
    "西安": [(108.949, 34.248), (108.883, 34.230), (109.010, 34.302)],
    "重庆": [(106.575, 29.596), (106.521, 29.543), (106.460, 29.488)],
    "南京": [(118.797, 32.032), (118.772, 32.082), (118.845, 32.010)],
    "长沙": [(112.979, 28.194), (112.896, 28.230), (113.010, 28.149)],
}


def parse_step_polyline(polyline_str):
    points = []
    for pair in polyline_str.split(";"):
        parts = pair.split(",")
        if len(parts) >= 2:
            points.append((float(parts[0]), float(parts[1])))
    return points


async def get_route_waypoints(origin_lng, origin_lat, dest_lng, dest_lat):
    url = "https://restapi.amap.com/v3/direction/driving"
    params = {
        "origin": f"{origin_lng},{origin_lat}",
        "destination": f"{dest_lng},{dest_lat}",
        "key": AMAP_KEY,
        "extensions": "base",
    }
    waypoints = [(origin_lng, origin_lat)]
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, params=params)
            data = resp.json()
            if data.get("status") != "1":
                return [], f"API status={data.get('status')}"
            if not data.get("route") or not data["route"].get("paths"):
                return [], "no route paths"
            path = data["route"]["paths"][0]
            for step in path.get("steps", []):
                polyline = step.get("polyline", "")
                if polyline:
                    waypoints.extend(parse_step_polyline(polyline))
            waypoints.append((dest_lng, dest_lat))
            return waypoints, None
    except Exception as e:
        return [], str(e)


def generate_track_from_waypoints(waypoints, start_time, end_time, num_points):
    if len(waypoints) < 2:
        return []
    total_duration = (end_time - start_time).total_seconds()
    segments = []
    segment_total = 0
    for i in range(len(waypoints) - 1):
        lng1, lat1 = waypoints[i]
        lng2, lat2 = waypoints[i + 1]
        dist = ((lng2 - lng1) ** 2 + (lat2 - lat1) ** 2) ** 0.5
        segments.append(((lng1, lat1), (lng2, lat2), max(dist, 0.00001)))
        segment_total += max(dist, 0.00001)
    if segment_total == 0:
        segment_total = 1

    points = []
    for i in range(num_points):
        ratio = i / (num_points - 1 + 1e-9)
        target = ratio * segment_total
        accumulated = 0
        seg_idx = 0
        seg_ratio = 0
        for j, ((lng1, lat1), (lng2, lat2), dist) in enumerate(segments):
            if accumulated + dist >= target or j == len(segments) - 1:
                seg_idx = j
                seg_ratio = (target - accumulated) / dist if dist > 0 else 0
                break
            accumulated += dist
        else:
            seg_idx = len(segments) - 1
            seg_ratio = 1

        (sl1, st1), (sl2, st2), _ = segments[min(seg_idx, len(segments) - 1)]
        lng = sl1 + (sl2 - sl1) * seg_ratio + random.uniform(-0.0002, 0.0002)
        lat = st1 + (st2 - st1) * seg_ratio + random.uniform(-0.0002, 0.0002)
        t = start_time + timedelta(seconds=total_duration * ratio)
        points.append((lng, lat, t))
    return points


async def fetch_single_route(origin_lng, origin_lat, dest_lng, dest_lat):
    return await get_route_waypoints(origin_lng, origin_lat, dest_lng, dest_lat)


async def seed():
    init_db()
    db = SessionLocal()
    try:
        if db.query(Vehicle).count() > 0:
            print("车辆数据已存在，跳过种子。使用 --reset 参数强制重新生成。")
            return

        now = datetime.now()
        all_routes = []
        for plate, vtype, name, phone, city, origin_lng, origin_lat in VEHICLES:
            dests = CITY_DESTINATIONS.get(city, [(origin_lng + 0.05, origin_lat + 0.05)])
            dest_lng, dest_lat = random.choice(dests)
            all_routes.append((plate, vtype, name, phone, city, origin_lng, origin_lat, dest_lng, dest_lat))

        print("正在调用高德路径规划 API 获取真实道路数据...")
        tasks = [fetch_single_route(oln, ola, dln, dla) for (*_, oln, ola, dln, dla) in all_routes]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        total_points = 0
        for (plate, vtype, name, phone, city, oln, ola, dln, dla), result in zip(all_routes, results):
            if isinstance(result, Exception):
                waypoints, err = [], str(result)
            else:
                waypoints, err = result

            v = Vehicle(plate=plate, vehicle_type=vtype, driver_name=name, driver_phone=phone)
            db.add(v)
            db.flush()

            start_dt = now - timedelta(days=3)
            if waypoints and len(waypoints) >= 2:
                num_points = random.randint(60, 100)
                points = generate_track_from_waypoints(waypoints, start_dt, now, num_points)
            else:
                points = []
                step_lng = (dln - oln) / 50
                step_lat = (dla - ola) / 50
                for i in range(50):
                    lng = oln + step_lng * i + random.uniform(-0.002, 0.002)
                    lat = ola + step_lat * i + random.uniform(-0.002, 0.002)
                    t = start_dt + timedelta(seconds=(now - start_dt).total_seconds() * i / 49)
                    points.append((lng, lat, t))

            for lng, lat, t in points:
                db.add(VehicleTrack(vehicle_id=v.id, longitude=lng, latitude=lat, recorded_at=t))

            n = len(points)
            total_points += n
            source = "道路" if waypoints else "直线(API失败)"
            print(f"  车辆 {plate} ({name}) {city} → {n} 个轨迹点 [{source}]")

        db.commit()
        print(f"种子数据创建完成: {len(VEHICLES)} 辆车, 总计 {total_points} 个轨迹点")

        # 随机设置 6/10 车辆为正在上报
        all_v = db.query(Vehicle).all()
        reporting = random.sample(all_v, min(6, len(all_v)))
        for v in reporting:
            v.is_reporting = True
        offline = [v for v in all_v if v not in reporting]
        for v in offline:
            v.is_reporting = False
        db.commit()
        print(f"上报状态: {len(reporting)} 辆上报中, {len(offline)} 辆离线")

    finally:
        db.close()


if __name__ == "__main__":
    if "--reset" in sys.argv:
        print("重置车辆数据...")
        init_db()
        db = SessionLocal()
        try:
            db.query(VehicleTrack).delete()
            db.query(Vehicle).delete()
            db.commit()
            print("旧数据已清除")
        finally:
            db.close()
    elif "--migrate" in sys.argv:
        print("迁移模式: 更新已有车辆的上报状态...")
        init_db()
        db = SessionLocal()
        try:
            all_v = db.query(Vehicle).all()
            if not all_v:
                print("无车辆数据，请先运行种子数据")
                db.close()
                sys.exit(0)
            reporting = random.sample(all_v, min(6, len(all_v)))
            reporting_ids = {v.id for v in reporting}
            for v in all_v:
                v.is_reporting = v.id in reporting_ids
            db.commit()
            plates = [v.plate for v in reporting]
            print(f"上报状态已更新: 上报中 → {plates}")
        finally:
            db.close()
        print("迁移完成")
        sys.exit(0)
    asyncio.run(seed())
