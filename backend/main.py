import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from .config import settings
from .device_manager import devices
from .mqtt_client import mqtt_service
from .websocket_manager import websockets

logging.basicConfig(level=logging.INFO)
ROOT = Path(__file__).resolve().parent.parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    websockets.loop = asyncio.get_running_loop()
    mqtt_service.start()
    async def expire_stale_devices():
        while True:
            await asyncio.sleep(2)
            for device in devices.mark_stale(settings.offline_after_seconds):
                await websockets.broadcast({"type": "device", "device": device})
                await websockets.broadcast({"type": "activity", "event": "ESP32 offline (telemetry timeout)", "device_id": device["device_id"], "at": device.get("last_seen")})
    task = asyncio.create_task(expire_stale_devices())
    yield
    task.cancel()
    mqtt_service.stop()


app = FastAPI(title="IoT Connectivity Monitor", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "frontend"), name="static")


@app.get("/")
async def home():
    return FileResponse(ROOT / "frontend" / "index.html")


@app.get("/telemetry")
async def telemetry_page():
    return FileResponse(ROOT / "frontend" / "index.html")


@app.get("/diagnostics")
async def diagnostics_page():
    return FileResponse(ROOT / "frontend" / "index.html")


@app.get("/api/health")
async def health():
    return {"status": "ok", "mqtt_connected": mqtt_service.connected, "mqtt_configured": mqtt_service.configured}


@app.get("/api/devices")
async def list_devices():
    return devices.list_devices()


@app.get("/api/devices/{device_id}")
async def get_device(device_id: str):
    item = devices.get_device(device_id)
    return item if item else {"detail": "Device not discovered", "device_id": device_id}


@app.get("/api/messages/latest")
async def latest_message():
    return {"message": devices.snapshot()["latest_message"], "messages_received": devices.messages_received}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websockets.connect(websocket)
    await websocket.send_json({"type": "snapshot", **devices.snapshot(), "broker": {"connected": mqtt_service.connected, "configured": mqtt_service.configured}})
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        websockets.disconnect(websocket)
