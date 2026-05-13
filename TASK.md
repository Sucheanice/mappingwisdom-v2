# MappingWisdom V2 — 野外作业气象安全监控系统

## 技术栈
- **后端**: Python FastAPI + SQLAlchemy + MySQL + WebSocket
- **前端**: Vue3 + TypeScript + Element Plus + MapLibre GL JS v5
- **AI**: LM Studio `qwen3.5-0.8b` @ 127.0.0.1:1234（关键词路由兜底，函数查询跳过 LLM 避免幻觉）
- **短信**: 中国网建 SMS 接口
- **外部 API**: 高德(地理编码/路径规划/天气) + QWeather(天气) + RainViewer(降水雷达) + Wolfx(地震)
- **底图**: 高德瓦片（GCJ-02坐标系）

## 目录
```
backend/          FastAPI 后端
  app/main.py     入口，注册路由 + WebSocket(/ws/alerts) + 天气/地震监听
  app/models.py   数据模型（WeatherAlert, EarthquakeEvent, Personnel 等 11 张表）
  app/routes/     REST 接口（personnel, locations, alerts, chat, weather,
                  vehicles, dashboard, earthquakes）
  app/services/   业务层（weather, monitor, ai_chat, sms, weather_record,
                  earthquake_monitor, ai_insights）
  import_earthquakes.py  历史地震 XLS 批量导入
  seed_alerts.py  天气预警种子数据（含 [姓名|城市] 前缀）
frontend/         Vue3 前端
  src/views/      6 个页面（MapView, PersonnelView, AlertView,
                  DashboardView, EarthquakeView）
  src/components/ ChatPanel（AI 对话 + WebSocket 地震消息）, SidePanel（车辆列表）
  src/api/        API 封装
  src/utils/      工具（weather, time）
```

## 已完成
- 人员 CRUD + 位置上报 + 高德地理编码
- 天气监控：自动轮询人员城市天气 → 记录快照(WeatherRecord) → 对比异常 → 告警 + 短信
- 天气异常检测（极端天气关键词、温度突变、大风），告警 message 含 [姓名|城市] 前缀
- 地震监控：Wolfx API 30s 轮询 → 保存 → WebSocket 推送 → 人员排查 → mag≥5 短信通知
- Chat 面板自动显示地震消息（WebSocket type=earthquake_chat），含人员排查结果
- 模拟地震按钮：完整触发保存+排查+广播链路，方便演示
- AI 对话：LLM 意图路由 + 关键词正则兜底 + 数据富化层直接返回摘要（跳过小模型二次生成）
- 地图（MapLibre GL + 高德瓦片，卫星/街道/简图切换）
- RainViewer 降水雷达叠加层 + 帧循环播放动画
- 人员位置标记（温度色标 + 天气标签 + 点击弹窗详情）
- 车辆管理 + 轨迹追踪（模拟种子数据）
- 仪表盘（人员/车辆/告警/城市天气/地震概况）
- 地震监测页（分页/筛选/统计/关键词搜索）
- 预警记录页（天气/地震分类、级别标签、人员列、分页）

## 待解决
- [ ] 小模型路由泛化差（非标准句式走 LLM 路由可能失败），缺对话历史
- [ ] 车辆轨迹为模拟种子数据，需真实 GPS 源
- [ ] 云图/卫星影像数据源未接入

## 已部署
- 2026-05-13: 首次部署到服务器 `10.62.11.15:/data4/mappingwisdom_v2/`
- 使用 `docker-compose.server.yml`，MySQL 用服务器本地（通过 host.docker.internal）
- nginx 反向代理，对外端口 8091，后端端口 8001
- LM Studio 配置为远程 `10.62.111.200:1234`

## 启动
```bash
# 后端（需 MySQL 运行中，数据库 mappingwisdom_v2）
cd backend && python -m uvicorn app.main:app --reload --port 8000

# 前端
cd frontend && npm run dev

# 种子数据
cd backend && python seed_vehicles.py && python seed_alerts.py
```

## 配置
- `.env` 在 `backend/` 下（已 gitignore，含 API Key）
- 数据库: MySQL `root:123456@localhost:3306/mappingwisdom_v2`
- 前端通过 vite proxy 代理到后端 :8000
