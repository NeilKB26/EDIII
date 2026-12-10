"""Publish clearly marked simulated ESP32 traffic through the configured broker."""
import argparse
import json
import signal
import ssl
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.config import settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device-id", default="ESP32-SIM-001")
    parser.add_argument("--interval", type=float, default=5)
    args = parser.parse_args()
    if not settings.mqtt_host:
        raise SystemExit("MQTT_HOST is empty. Configure .env before starting the simulator.")
    if not args.device_id.startswith("ESP32-SIM-"):
        raise SystemExit("Simulated device IDs must start with ESP32-SIM-.")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"{args.device_id}-publisher", protocol=mqtt.MQTTv311)
    if settings.mqtt_username:
        client.username_pw_set(settings.mqtt_username, settings.mqtt_password)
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
        while True:
            if not client.is_connected():
                time.sleep(1)
                continue
            count += 1
            payload = {"device_id": args.device_id, "simulated": True, "sequence": count,
                       "sent_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                       "test": {"label": "SIMULATED CONNECTIVITY DATA", "message": "not physical sensor telemetry"}}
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
