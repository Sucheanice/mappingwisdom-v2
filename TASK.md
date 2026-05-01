# MappingWisdom V2 — 野外作业气象安全监控系统

## 技术栈
- **后端**: Python FastAPI + SQLAlchemy + MySQL + WebSocket
- **前端**: Vue3 + TypeScript + Element Plus + MapLibre GL JS v5
- **AI**: LM Studio `qwen3.5-9b` @ 10.62.111.200:1234
- **外部 API**: 高德(地理编码/路径规划) + 和风天气(QWeather) + RainViewer(降水雷达)
- **短信**: 中国网建 SMS 接口
- **底图**: 高德瓦片（GCJ-02坐标系，与高德geocode结果匹配）

## 目录
```
backend/          FastAPI 后端
  app/main.py     入口，注册路由 + WebSocket
  app/models.py   数据模型（Personnel, LocationReport, WeatherRecord, WeatherAlert, Vehicle, VehicleTrack）
  app/routes/     接口层（personnel, locations, alerts, chat, weather, vehicles）
  app/services/   业务层（weather, monitor, ai_chat, sms, weather_record）
  seed_vehicles.py 车辆种子数据脚本
frontend/         Vue3 前端
  src/views/      页面（MapView, PersonnelView, AlertView）
  src/components/ 组件（ChatPanel）
  src/api/        API 封装
  src/utils/      工具（windField.ts — 已废弃，风向流功能已移除）
```

## 已完成功能
- 人员 CRUD + 位置上报（高德地理编码 → GCJ-02坐标）
- 实时天气查询 + 7天预报（和风天气 v7 API）
- 天气异常检测 + 自动告警（温度骤变/极端天气）
- WebSocket 实时推送告警
- SMS 短信通知
- AI 对话助手（LLM 路由 → 函数调用 → 流式回复）
- 地图展示（MapLibre GL JS + 高德瓦片底图，中文标注）
  - 卫星 / 街道详图 / 简图 三种底图切换
- RainViewer 降水雷达叠加层（可开关，z<=6显示，z>=7自动隐藏）
- 人员位置标记 + 点击查看详情 + 天气信息弹窗
  - 温度色标：蓝色(-20°)→绿色(15°)→橙色(30°)→红色(40°)
  - 标签含：天气emoji、温度、风向风力、湿度
- 车辆管理 + 轨迹追踪（三角图标，高德路径规划生成）
- 数据库 MySQL（mappingwisdom_v2，36人/5位置/10车）

## 已移除
- 风向流粒子动画 — 多次调试 Canvas 2D 叠加层不可见，疑似 MapLibre GL v5 WebGL 渲染层与 Canvas 2D 冲突，已移除

## 待解决（待办）
- [ ] **降水雷达动画**：RainViewer 提供 past(过去2h) + nowcast(未来2h) 多帧数据，当前只用最新一帧静态图。应改为循环播放帧序列，展示降水动态变化
- [ ] **和风天气更多数据**：后端已拉取 humidity/visibility/pressure/uvIndex/precip 等字段，前端仅在标签中展示风向/湿度，可扩展更多可视化层
- [ ] 车辆轨迹需真实 GPS 数据源（当前为模拟种子数据）
- [ ] 云图/卫星影像数据源（待调研）
- [ ] 自动监控目前关闭（ENABLE_AUTO_MONITOR=false）
- [ ] AI 对话缺少对话历史，每轮独立
- [ ] 前端路由只有 3 个页面（无车辆管理独立页、无仪表板）
- [ ] 无用户登录/权限系统
- [ ] 无 Docker 部署配置
- [ ] 数据缺少分页，全量返回
- [ ] `windField.ts` 可删除（风向流已移除），待清理

## 启动
```bash
# 后端（需 MySQL 运行中，数据库 mappingwisdom_v2）
cd backend && python -m uvicorn app.main:app --reload --port 8000

# 前端
cd frontend && npm run dev

# 种子数据
cd backend && python seed_vehicles.py          # 10辆车模拟轨迹
cd backend && python seed_vehicles.py --reset  # 清除后重新生成
```

## 配置
- `.env` 在 `backend/` 下，包含 API Key + DB 连接
- 数据库: MySQL `root:123456@localhost:3306/mappingwisdom_v2`
- 前端通过 vite proxy 代理到后端 :8000
- RainViewer 通过后端 `/api/weather/rainviewer/metadata` 代理 + vite tile proxy
