import sqlite3
import logging
import ssl
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

from .config import settings
from .device_manager import devices
from .telemetry_baseline import validate, validate_status
from .telemetry_store import store
from .websocket_manager import websockets

log = logging.getLogger(__name__)


class MQTTService:
    def __init__(self):
        self.client = None
        self.connected = False
        self.configured = bool(settings.mqtt_host)

    def start(self):
        if not self.configured:
            log.warning("MQTT_HOST is empty; backend will run without broker connection")
            return
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=settings.mqtt_client_id, protocol=mqtt.MQTTv311)
        if settings.mqtt_username:
            self.client.username_pw_set(settings.mqtt_username, settings.mqtt_password)
        if settings.mqtt_use_tls:
            self.client.tls_set(cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLS_CLIENT)
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message
        self.client.connect_async(settings.mqtt_host, settings.mqtt_port, keepalive=30)
        self.client.loop_start()

    def stop(self):
        if self.client:
            self.client.disconnect()
            self.client.loop_stop()

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        self.connected = reason_code == 0
        if self.connected:
            client.subscribe([(settings.telemetry_topic, 1), (settings.status_topic, 1)])
        websockets.publish_from_thread({"type": "broker", "connected": self.connected, "configured": self.configured})

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties):
        was_connected, self.connected = self.connected, False
        if was_connected:
            websockets.publish_from_thread({"type": "broker", "connected": False, "configured": self.configured})

    def _on_message(self, client, userdata, message):
        try:
            parts = message.topic.split("/")
            if len(parts) != 3 or parts[0] != "devices" or not devices.valid_device_id(parts[1]):
                raise ValueError("Unexpected MQTT topic")
            if message.topic.endswith("/telemetry"):
                received_at = datetime.now(timezone.utc)
                source_bytes = bytes(message.payload)
                packet = validate(parts[1], source_bytes)
                item, device = devices.telemetry(
                    message.topic, source_bytes, packet,
                    lambda row: store.save_baseline(row, source_bytes, received_at),
                )
                websockets.publish_from_thread({"type": "telemetry", "message": item, "device": device,
                                                "messages_received": devices.messages_received})
                websockets.publish_from_thread({"type": "activity", "event": "Telemetry received", "device_id": device["device_id"], "at": item["received_at"]})
            elif message.topic.endswith("/status"):
                validate_status(parts[1], message.payload)
                device = devices.status(message.topic, message.payload)
                websockets.publish_from_thread({"type": "device", "device": device})
                websockets.publish_from_thread({"type": "activity", "event": f"ESP32 {device['status']}", "device_id": device["device_id"], "at": device.get("last_seen")})
        except (ValueError, TypeError) as exc:
            count = devices.record_invalid()
            websockets.publish_from_thread({"type": "invalid", "invalid_messages": count})
            log.warning("Ignoring malformed MQTT message on %s: %s", message.topic, exc)
        except sqlite3.Error:
            log.exception("Could not store MQTT telemetry on %s", message.topic)


mqtt_service = MQTTService()
