# MappingWisdom V2 本地开发指南

## 环境要求

- Python 3.10+
- Node.js 18+
- MySQL 8.0（本机或远程）
- Git

## 第一步：克隆项目

```bash
git clone <仓库地址> mappingwisdom-v2
cd mappingwisdom-v2
```

## 第二步：配置后端

### 1. 创建虚拟环境

```bash
cd backend
python -m venv venv
.\venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/Mac
```

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

**注意**：如果遇到 MySQL 连接错误提示缺少 `cryptography`，执行：

```bash
pip install cryptography
```

### 3. 配置环境变量

复制配置文件并编辑：

```bash
copy .env.server .env  # 以服务器配置为模板
# 或直接编辑 .env 文件
```

编辑 `backend/.env`，确保以下配置正确：

```ini
# 高德地图 API Keys（多个用逗号分隔，自动轮询）
AMAP_API_KEYS=key1,key2,key3

# 数据库配置（修改为你的本地MySQL信息）
DATABASE_URL=mysql+pymysql://root:你的密码@localhost:3306/mappingwisdom_v2

### 4. 创建数据库

登录 MySQL 执行：

```sql
CREATE DATABASE mappingwisdom_v2 CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

确保 `mappingwisdom_v2` 数据库存在，后端启动时会自动创建表。

### 5. 启动后端

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

后端启动成功后会看到类似输出：

```
Uvicorn running on http://0.0.0.0:8000
```

## 第三步：配置前端

### 1. 安装依赖

```bash
cd frontend
npm install
```

### 2. 启动开发服务器

```bash
npm run dev
```

前端启动后访问 `http://localhost:5173`

## 第四步：导入种子数据（可选）

首次运行如果需要演示数据：

```bash
cd backend
python seed_data.py
python seed_vehicles.py
python seed_alerts.py
```

## 注意事项

### 1. 数据库连接

- 本地开发使用 `localhost:3306`
- 服务器部署使用 `host.docker.internal:3306`（通过 Docker 访问宿主机 MySQL）
- 如需切换环境，修改 `backend/.env` 中的 `DATABASE_URL`

### 2. 环境配置切换

项目中包含两个配置文件：
- `.env` — 当前生效的本地配置
- `.env.server` — 服务器部署配置

切换方法：直接修改 `.env` 文件内容

### 3. AI 对话功能

AI 对话依赖 LM Studio：
- 下载并安装 [LM Studio](https://lmstudio.ai/)
- 加载 `qwen3.5-9b` 或其他模型
- 启动本地服务器（默认端口 1234）
- 如果不使用 AI 功能，可忽略此步骤，不影响其他功能

### 4. 端口占用

确保以下端口未被占用：
- `8000` — 后端 API
- `5173` — 前端开发服务器
- `3306` — MySQL 数据库

### 5. Windows 特殊说明

- 使用 PowerShell 或 CMD 执行命令
- 虚拟环境激活：`.\venv\Scripts\activate`
- 如遇权限问题，以管理员身份运行终端

## 常见问题

### Q: 启动后端时报错 `cryptography` 相关

A: 执行 `pip install cryptography`

### Q: MySQL 连接失败

A: 检查：
1. MySQL 服务是否启动
2. `.env` 中的用户名密码是否正确
3. 数据库 `mappingwisdom_v2` 是否存在

### Q: 前端无法访问后端 API

A: 检查 `.env` 中是否有 `VITE_API_BASE_URL` 配置，或在 `vite.config.ts` 中配置代理

### Q: 地图不显示

A: 检查 `AMAP_API_KEY` 是否配置正确，且该 Key 已开通 Web JS API 服务
