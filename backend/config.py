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
    ract_block_size: int = int(os.getenv("RACT_BLOCK_SIZE", "32"))
    ract_timeout: float = float(os.getenv("RACT_TIMEOUT_SECONDS", "30"))
    ract_minimum_savings: float = float(os.getenv("RACT_MINIMUM_SAVINGS_PERCENT", "2"))
    ract_retain_raw: bool = _bool("RACT_RETAIN_RAW", True)
    telemetry_db: str = os.getenv('TELEMETRY_DB_PATH', 'data/telemetry.sqlite3')
    offline_after_seconds: int = int(os.getenv("DEVICE_OFFLINE_AFTER_SECONDS", "45"))


settings = Settings()
