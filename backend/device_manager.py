import json
import threading
from datetime import datetime, timezone


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class DeviceManager:
    """Small in-memory registry populated only by broker messages."""

    def __init__(self):
        self.devices: dict[str, dict] = {}
        self.messages_received = 0
        self.invalid_messages = 0
        self.latest_message: dict | None = None
        self.lock = threading.RLock()

    @staticmethod
    def valid_device_id(value: str) -> bool:
        return bool(value) and len(value) <= 64 and all(c.isalnum() or c in "-_" for c in value)

    def telemetry(self, topic: str, payload: bytes, packet: dict, persist) -> tuple[dict, dict]:
        parts = topic.split("/")
        if len(parts) != 3 or parts[0] != "devices" or parts[2] != "telemetry" or not self.valid_device_id(parts[1]):
            raise ValueError("Unexpected telemetry topic")
        device_id, received_at = parts[1], now_iso()
        raw_text = payload.decode("utf-8")
        message = {"device_id": device_id, "topic": topic, "received_at": received_at,
                   "payload": packet,
                   "raw_payload": raw_text, "is_json": True}
        persist(message)
        with self.lock:
            device = self.devices.setdefault(device_id, {"device_id": device_id, "simulated": device_id.startswith("ESP32-SIM-"), "status": "unknown", "last_seen": None, "message_count": 0})
            device.update(status="online", last_seen=received_at)
            if packet.get("schema") == "fieldlink.baseline.v1":
                device.update(firmware_version=packet["firmware_version"], sensors=packet["sensors"])
            else:
                device.update(firmware_version=None, sensors=None)
            device["latest_reading"] = packet
            device["message_count"] += 1
            self.messages_received += 1
            self.latest_message = message
        return message, dict(device)

    def status(self, topic: str, payload: bytes) -> dict:
        parts = topic.split("/")
        if len(parts) != 3 or parts[0] != "devices" or parts[2] != "status" or not self.valid_device_id(parts[1]):
            raise ValueError("Unexpected status topic")
        try:
            body = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            body = payload.decode("utf-8", errors="replace").strip().lower()
        value = body.get("status") if isinstance(body, dict) else body
        status = "online" if value == "online" else "offline" if value == "offline" else "unknown"
        device_id = parts[1]
        with self.lock:
            device = self.devices.setdefault(device_id, {"device_id": device_id, "simulated": device_id.startswith("ESP32-SIM-"), "status": "unknown", "last_seen": None, "message_count": 0})
            device["status"] = status
            if status == "online":
                device["last_seen"] = now_iso()
            return dict(device)

    def mark_stale(self, timeout: int) -> list[dict]:
        cutoff = datetime.now(timezone.utc).timestamp() - timeout
        changed = []
        with self.lock:
            for device in self.devices.values():
                seen = device.get("last_seen")
                if device["status"] == "online" and seen:
                    if datetime.fromisoformat(seen).timestamp() < cutoff:
                        device["status"] = "offline"
                        changed.append(dict(device))
        return changed

    def list_devices(self) -> list[dict]:
        with self.lock:
            return [dict(d) for d in self.devices.values()]

    def get_device(self, device_id: str) -> dict | None:
        with self.lock:
            device = self.devices.get(device_id)
            return dict(device) if device else None

    def record_invalid(self):
        with self.lock:
            self.invalid_messages += 1
            return self.invalid_messages

    def snapshot(self) -> dict:
        with self.lock:
            return {"devices": [dict(d) for d in self.devices.values()], "messages_received": self.messages_received, "invalid_messages": self.invalid_messages, "latest_message": self.latest_message}


devices = DeviceManager()
