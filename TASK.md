# MappingWisdom V2 — 野外作业气象安全监控系统

## 技术栈
- **后端**: Python FastAPI + SQLAlchemy + MySQL + WebSocket
- **前端**: Vue3 + TypeScript + Element Plus + MapLibre GL JS v5
- **AI**: Ollama `qwen3.5:4b` @ localhost:11434
- **外部 API**: 高德(地理编码/路径规划/天气) + RainViewer(降水雷达) + Wolfx(地震)
- **短信**: 中国网建 SMS 接口
- **底图**: 高德瓦片（GCJ-02坐标系）

## 目录
```
backend/          FastAPI 后端
  app/main.py     入口，注册路由 + WebSocket + 地震监听
  app/models.py   数据模型（11张表）
  app/routes/     接口层（personnel, locations, alerts, chat, weather,
                  vehicles, dashboard, earthquakes）
  app/services/   业务层（weather, monitor, ai_chat, sms, weather_record,
                  earthquake_monitor, ai_insights）
  import_earthquakes.py  历史10000条地震 XLS 导入脚本
frontend/         Vue3 前端
  src/views/      6个页面（MapView, PersonnelView, AlertView,
                  DashboardView, WindyView, EarthquakeView）
  src/components/ 组件（ChatPanel, SidePanel）
  src/api/        API 封装
  src/utils/      工具（weather, time）
```

## 已完成
- 人员 CRUD + 位置上报 + 高德地理编码
- 实时天气查询 + 7天预报（高德天气 API）
- 天气异常检测 + WebSocket 实时推送告警
- SMS 短信通知（极端天气 → 单人员，监控模式）
- AI 对话助手（LLM 意图路由 → 拒绝/数据查询/聊天 + 数据富化层）
- 地图（MapLibre GL + 高德瓦片，卫星/街道/简图切换）
- RainViewer 降水雷达叠加层 + 帧循环播放动画
- 人员位置标记（温度色标、天气标签、点击弹窗详情）
- 车辆管理 + 轨迹追踪（三角图标 + 路径规划）
- 仪表盘（人员/车辆/告警/城市天气/系统状态概览）
- Windy 嵌入页
- 地震监测：Wolfx API 实时轮询 + 历史 10000 条 + 独立页面(分页/筛选) +
  地图震中脉冲标记 + 顶栏通知条

## 待解决
- [ ] AI 对话不稳定（qwen3.5:4b thinking model 消耗大量 token），缺对话历史
- [ ] 车辆轨迹为模拟种子数据，需真实 GPS 源
- [ ] 自动天气监控未启用（ENABLE_AUTO_MONITOR=false）
- [x] 地震短信通知（震中反向地理编码 → 找附近签到人员 → 群发 SMS）
- [ ] 无用户登录/权限系统
- [ ] 无 Docker 部署配置
- [ ] 云图/卫星影像数据源未接入

## 启动
```bash
# 后端（需 MySQL 运行中，数据库 mappingwisdom_v2）
cd backend && python -m uvicorn app.main:app --reload --port 8000

# 前端
cd frontend && npm run dev

# 种子数据
cd backend && python seed_vehicles.py
```

## 配置
- `.env` 在 `backend/` 下
- 数据库: MySQL `root:123456@localhost:3306/mappingwisdom_v2`
- 前端通过 vite proxy 代理到后端 :8000
