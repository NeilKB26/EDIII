import asyncio
import json


class WebSocketManager:
    def __init__(self):
        self.connections = set()
        self.loop = None

    async def connect(self, websocket):
        await websocket.accept()
        self.connections.add(websocket)

    def disconnect(self, websocket):
        self.connections.discard(websocket)

    async def broadcast(self, event: dict):
        failed = []
        for websocket in tuple(self.connections):
            try:
                await websocket.send_text(json.dumps(event))
            except Exception:
                failed.append(websocket)
        for websocket in failed:
            self.disconnect(websocket)

    def publish_from_thread(self, event: dict):
        if self.loop and self.loop.is_running():
            asyncio.run_coroutine_threadsafe(self.broadcast(event), self.loop)


websockets = WebSocketManager()
