# MappingWisdom V2 部署指南

## 架构

```
docker-compose up
    ├── mysql:8.0      (内部端口 3306, 宿主机也暴露 3306)
    ├── backend:8000   (FastAPI, 内部端口 8000)
    └── nginx:80       (反向代理, 对外端口 80)
```

nginx 接收所有 HTTP 请求：
- `/api/*` → 代理到 backend:8000
- `/ws/*`  → WebSocket 代理到 backend:8000
- `/rainviewer-tiles/*` → 代理到 tilecache.rainviewer.com
- 其他请求 → 返回前端 SPA (`frontend/dist/`)

## 前置条件

- 服务器需安装 Docker 和 Docker Compose v2（`docker compose` 命令可用）
- 宿主机开放端口 **80**（HTTP）和 **3306**（MySQL）
- LM Studio 不需要在 Docker 内运行（见下方"AI 对话"章节）

## 第一步：拉取代码

```bash
git clone <你的仓库地址> mappingwisdom-v2
cd mappingwisdom-v2
```

## 第二步：准备 .env

确保 `backend/.env` 文件存在且内容正确。**关键**：`mysql_host` 必须改为 Docker Compose 中的服务名 `mysql`。

```ini
# backend/.env

# MySQL（Docker 内）
mysql_host=mysql
mysql_port=3306
mysql_user=root
mysql_password=123456
mysql_db=mappingwisdom_v2

# 高德 API
amap_api_key=你的高德key

# QWeather API
qweather_api_host=你的QWeather host
qweather_api_key=你的QWeather key

# 短信 API
sms_account=你的短信账号
sms_password=你的短信密码

# LM Studio（宿主机地址，Docker 内访问用 host.docker.internal）
lm_studio_base_url=http://host.docker.internal:1234/v1
lm_studio_model=qwen3.5-0.8b

# 天气监控
weather_monitor_interval=600
enable_auto_monitor=true
```

如果服务器上不运行 LM Studio，前端 AI 对话功能将返回"AI 服务暂不可用"，其他功能不受影响。要启用 AI 对话，需在宿主机安装并运行 [LM Studio](https://lmstudio.ai/)，加载 `qwen3.5-0.8b` 模型并启动本地服务（端口 1234）。

## 第三步：构建前端

```bash
cd frontend
npm install
npm run build
cd ..
```

`npm run build` 会在 `frontend/dist/` 生成静态文件，nginx 直接挂载该目录。

## 第四步：启动服务

```bash
docker compose up -d --build
```

首次启动后端会自动建表（`init_db()`）。查看日志：

```bash
docker compose logs -f backend
```

## 第五步：导入种子数据

等 MySQL 健康检查通过后执行：

```bash
docker compose exec backend python seed_data.py
docker compose exec backend python seed_vehicles.py
docker compose exec backend python seed_alerts.py
```

## 访问

浏览器打开 `http://<服务器IP>`，应看到 MappingWisdom 登录页。

## 常用命令

```bash
docker compose ps              # 查看服务状态
docker compose logs -f         # 查看所有日志
docker compose restart backend # 重启后端
docker compose stop            # 停止所有服务
docker compose up -d           # 启动（不重新构建）
docker compose down            # 停止并删除容器（数据卷保留）
docker compose down -v         # 停止并删除数据卷（MySQL 数据丢失！）
```

## 注意事项

1. **MySQL 数据持久化**：数据存在 Docker 卷 `mysql_data` 中，`docker compose down` 不会删除，除非加 `-v` 参数。
2. **端口冲突**：如果宿主机 3306 已有 MySQL，修改 `docker-compose.yml` 中 mysql 的 `ports` 为 `"3307:3306"` 并同步修改 .env 的 `mysql_port`。
3. **nginx 已容器化**：不需要在宿主机单独安装 nginx，docker-compose 中包含 nginx 服务。
4. **RainViewer 降水雷达**：nginx 已配置 `/rainviewer-tiles/` 代理到 `tilecache.rainviewer.com`，前端可直接使用。
5. **WebSocket**：nginx 已配置 `/ws/` 路径支持 WebSocket 升级（Upgrade/Connection headers），地震推送和告警推送正常工作。
