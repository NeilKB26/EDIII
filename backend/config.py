import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    mqtt_host: str = os.getenv("MQTT_HOST", "").strip()
    mqtt_port: int = int(os.getenv("MQTT_PORT", "8883"))
    mqtt_username: str = os.getenv("MQTT_USERNAME", "")
    mqtt_password: str = os.getenv("MQTT_PASSWORD", "")
    mqtt_use_tls: bool = _bool("MQTT_USE_TLS", True)
    mqtt_client_id: str = os.getenv("MQTT_CLIENT_ID", "iot-monitor-backend")
    telemetry_topic: str = os.getenv("MQTT_TELEMETRY_TOPIC", "devices/+/telemetry")
    status_topic: str = os.getenv("MQTT_STATUS_TOPIC", "devices/+/status")
    offline_after_seconds: int = int(os.getenv("DEVICE_OFFLINE_AFTER_SECONDS", "45"))


settings = Settings()
