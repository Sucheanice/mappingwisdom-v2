# MappingWisdom V2 部署指南

## 架构

```
服务器本地
    ├── MySQL 8.0  (端口 3306)
    ├── LM Studio  (10.62.111.200:1234)
    └── Docker
            ├── backend:8000  (FastAPI, 端口映射 8001)
            └── nginx:80     (反向代理, 端口映射 8091)
```

nginx 接收所有 HTTP 请求：
- `/api/*` → 代理到 backend:8000
- `/ws/*`  → WebSocket 代理到 backend:8000
- `/rainviewer-tiles/*` → 代理到 tilecache.rainviewer.com
- 其他请求 → 返回前端 SPA (`frontend/dist/`)

## 前置条件

- 服务器需安装 Docker 和 Docker Compose v2
- 服务器本地 MySQL 8.0 已安装并运行（端口 3306）
- 数据库 `mappingwisdom_v2` 已创建
- LM Studio 在远程服务器 `10.62.111.200:1234` 运行（可选）
- 宿主机开放端口 **8091**（HTTP）和 **3306**（MySQL）

## 第一步：拉取代码

```bash
git clone <你的仓库地址> mappingwisdom-v2
cd mappingwisdom-v2
```

## 第二步：准备 .env.server

确保 `backend/.env.server` 文件存在且内容正确。

```ini
# backend/.env.server

# 高德地图 API Keys（多个用逗号分隔，自动轮询）
AMAP_API_KEYS=你的高德key1,你的高德key2

# MySQL（服务器本地，通过 host.docker.internal 访问）
DB_MODE=mysql
DATABASE_URL=mysql+pymysql://root:密码@host.docker.internal:3306/mappingwisdom_v2

# 短信 API
SMS_ACCOUNT=你的短信账号
SMS_PASSWORD=你的短信密码

# 天气监控
WEATHER_MONITOR_INTERVAL=600
ENABLE_AUTO_MONITOR=true

# LM Studio（远程服务器）
LM_STUDIO_BASE_URL=http://10.62.111.200:1234/v1
LM_STUDIO_MODEL=qwen/qwen3.5-9b
```

> **关键**：Docker 内通过 `host.docker.internal` 访问宿主机 MySQL，不要写成 `localhost`。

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
docker compose -f docker-compose.server.yml up -d --build
```

首次启动后端会自动建表（`init_db()`）。查看日志：

```bash
docker compose -f docker-compose.server.yml logs -f backend
```

## 第五步：导入种子数据

```bash
docker compose -f docker-compose.server.yml exec backend python seed_vehicles.py
docker compose -f docker-compose.server.yml exec backend python seed_alerts.py
```

## 访问

- 前端：`http://<服务器IP>:8091`
- 后端 API：`http://<服务器IP>:8001`

## 常用命令

```bash
# 服务状态
docker compose -f docker-compose.server.yml ps

# 查看日志
docker compose -f docker-compose.server.yml logs -f

# 重启后端
docker compose -f docker-compose.server.yml restart backend

# 停止所有服务
docker compose -f docker-compose.server.yml stop

# 启动（不重新构建）
docker compose -f docker-compose.server.yml up -d

# 停止并删除容器
docker compose -f docker-compose.server.yml down
```

## 注意事项

1. **MySQL 在服务器本地**：不在 Docker 内，后端通过 `host.docker.internal` 访问
2. **端口映射**：`backend:8000 → 宿主机:8001`，`nginx:80 → 宿主机:8091`
3. **nginx 已容器化**：不需要在宿主机单独安装 nginx
4. **RainViewer 降水雷达**：nginx 已配置 `/rainviewer-tiles/` 代理
5. **WebSocket**：nginx 已配置 `/ws/` 路径支持 WebSocket 升级
6. **LM Studio 远程**：配置远程地址 `10.62.111.200:1234`，如果不可用 AI 对话功能会返回"AI 服务暂不可用"

## 代码同步（Windows 本地 → 服务器）

### 本地打包

```powershell
cd D:\claude-code\workspace\mappingwisdom-v2
Compress-Archive -Path "backend\*" -DestinationPath "backend.zip" -Force
```

> 注意：Windows tar 的 `-xclude` 参数有 bug，请使用 `Compress-Archive`。

### 上传到服务器

```powershell
scp backend.zip root@10.62.11.15:/data4/mappingwisdom_v2/
```

### 服务器部署

```bash
cd /data4/mappingwisdom_v2

# 1. 停止旧容器
docker compose -f docker-compose.server.yml stop backend

# 2. 备份旧代码（可选）
mv backend backend_old_$(date +%Y%m%d%H%M%S)

# 3. 解压新代码
unzip -o backend.zip -d backend

# 4. 重启后端
docker compose -f docker-compose.server.yml up -d backend

# 5. 查看日志确认启动成功
docker logs mw-backend-v2 --tail 30
```

### 常见错误排查

| 错误信息 | 原因 | 解决方案 |
|---------|------|---------|
| `ImportError: cannot import name 'xxx'` | 后端代码未同步 | 按上方流程重新上传 backend 目录 |
| `502 Bad Gateway` | nginx 无法连接后端 | 检查后端是否启动成功 `docker logs mw-backend-v2` |
| `Can't connect to MySQL server` | MySQL 连接失败 | 检查 `host.docker.internal` 是否正确，MySQL 是否允许远程连接 |
| `WebSocket connection failed` | 后端 WebSocket 未启动 | 确认后端代码同步后重启 |
| `tar: Couldn't visit directory` | Windows tar 参数问题 | 使用 `Compress-Archive` 代替 tar |

## 历史部署记录

- 2026-05-13: 首次部署到服务器 `10.62.11.15:/data4/mappingwisdom_v2/`
