"""Publish clearly marked simulated ESP32 traffic through the configured broker."""
import argparse
import json
import os
import signal
import ssl
import sys
import time
from pathlib import Path

import paho.mqtt.client as mqtt
from dotenv import dotenv_values

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.config import settings
from backend.telemetry_baseline import SENSORS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device-id", default="ESP32-SIM-001")
    parser.add_argument("--interval", type=float, default=5)
    parser.add_argument("--count", type=int, help="Stop after this many messages")
    args = parser.parse_args()
    if args.interval <= 0 or (args.count is not None and args.count < 1):
        parser.error("interval and count must be positive")
    if not settings.mqtt_host:
        raise SystemExit("MQTT_HOST is empty. Configure .env before starting the simulator.")
    if not args.device_id.startswith("ESP32-SIM-"):
        raise SystemExit("Simulated device IDs must start with ESP32-SIM-.")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"{args.device_id}-publisher", protocol=mqtt.MQTTv311)
    local = dotenv_values(Path(__file__).resolve().parents[1] / ".env.simulator")
    username = os.getenv("MQTT_SIMULATOR_USERNAME", local.get("MQTT_USERNAME", settings.mqtt_username))
    password = os.getenv("MQTT_SIMULATOR_PASSWORD", local.get("MQTT_PASSWORD", settings.mqtt_password))
    if username:
        client.username_pw_set(username, password)
    if settings.mqtt_use_tls:
        client.tls_set(cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    client.will_set(f"devices/{args.device_id}/status", json.dumps({"status": "offline", "simulated": True}), qos=1, retain=True)

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            client.publish(f"devices/{args.device_id}/status", json.dumps({"status": "online", "simulated": True}), qos=1, retain=True)
            print("Connected/reconnected; published online status", flush=True)

    client.on_connect = on_connect
    client.connect(settings.mqtt_host, settings.mqtt_port, keepalive=30)
    client.loop_start()
    try:
        deadline = time.monotonic() + 10
        while not client.is_connected() and time.monotonic() < deadline:
            time.sleep(.1)
        if not client.is_connected():
            raise SystemExit("Timed out connecting to MQTT broker")
        print(f"Connected; publishing simulated device {args.device_id}. Ctrl+C to stop.", flush=True)
        count = 0
        started = time.monotonic()
        while args.count is None or count < args.count:
            if not client.is_connected():
                time.sleep(1)
                continue
            count += 1
            payload = {
                "schema": "fieldlink.baseline.v1", "device_id": args.device_id,
                "simulated": True, "sequence_number": count,
                "uptime_ms": int((time.monotonic() - started) * 1000),
                "firmware_version": "simulator-1.0.0", "wifi_rssi_dbm": None,
                "sensors": dict.fromkeys(SENSORS, False),
                **{field: None for fields in SENSORS.values() for field in fields},
            }
            info = client.publish(f"devices/{args.device_id}/telemetry", json.dumps(payload), qos=1)
            info.wait_for_publish(5)
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError(f"publish failed: rc={info.rc}")
            print(f"Published telemetry #{count}", flush=True)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("Stopping simulator", flush=True)
    finally:
        if client.is_connected():
            client.publish(f"devices/{args.device_id}/status", json.dumps({"status": "offline", "simulated": True}), qos=1, retain=True).wait_for_publish(5)
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
