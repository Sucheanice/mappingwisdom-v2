import asyncio
import threading
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.database import init_db
from app.routes import personnel, locations, alerts, chat
from app.routes import weather_route, vehicles, dashboard, earthquakes, settings
from app.services.monitor import start_monitor, on_alert
from app.services.earthquake_monitor import start_earthquake_monitor, set_broadcast as set_eq_broadcast

ws_clients: list[WebSocket] = []


async def _broadcast(data: dict):
    dead = []
    for ws in ws_clients:
        try:
            await ws.send_json(data)
        except Exception:
            dead.append(ws)
    for ws in dead:
        try:
            ws_clients.remove(ws)
        except ValueError:
            pass

on_alert(_broadcast)
set_eq_broadcast(_broadcast)


async def _run_monitor():
    await start_monitor()


async def _run_eq_monitor():
    await start_earthquake_monitor()


def _warm_up_llm():
    try:
        from app.services.ai_chat import _get_client
        from app.config import settings
        client = _get_client()
        client.chat.completions.create(
            model=settings.lm_studio_model,
            messages=[{"role": "user", "content": "OK"}],
            max_tokens=5,
            temperature=0,
        )
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    threading.Thread(target=_warm_up_llm, daemon=True).start()
    task = asyncio.create_task(_run_monitor())
    eq_task = asyncio.create_task(_run_eq_monitor())
    try:
        yield
    finally:
        for t in (task, eq_task):
            t.cancel()
        try:
            await task
            await eq_task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="MappingWisdom V2", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(personnel.router, prefix="/api")
app.include_router(locations.router, prefix="/api")
app.include_router(alerts.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(weather_route.router, prefix="/api")
app.include_router(settings.router, prefix="/api")
app.include_router(vehicles.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(earthquakes.router, prefix="/api")


@app.websocket("/ws/alerts")
async def alerts_ws(websocket: WebSocket):
    await websocket.accept()
    ws_clients.append(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_clients.remove(websocket)
