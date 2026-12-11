"""Run separately with python tests/simulator_smoke.py after installing amqtt and httpx."""
import asyncio
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import paho.mqtt.client as mqtt
from amqtt.broker import Broker
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def verify():
    from backend.main import app

    with TestClient(app) as client:
        for _ in range(100):
            if client.get("/api/health").json()["mqtt_connected"]:
                break
            time.sleep(.05)
        else:
            raise AssertionError("Backend MQTT connection timed out")
        subprocess.run(
            [sys.executable, str(ROOT / "tools/mqtt_simulator.py"), "--interval", ".2", "--count", "2"],
            check=True, timeout=15,
        )
        for _ in range(100):
            history = client.get("/api/telemetry/history?device_id=ESP32-SIM-001").json()["readings"]
            device = client.get("/api/devices/ESP32-SIM-001").json()
            if len(history) == 2 and device.get("status") == "offline":
                break
            time.sleep(.05)
        else:
            raise AssertionError((history, device))
        assert device["simulated"] and device["message_count"] == 2
        assert history[0]["payload"]["sequence_number"] == 2
        assert history[0]["payload"]["usb_input_power_w"] is None
        previous_invalid = client.get("/api/health").json()["invalid_messages"]
        publisher = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        publisher.connect("127.0.0.1", int(os.environ["MQTT_PORT"]))
        publisher.loop_start()
        try:
            publisher.publish("devices/ESP32-SIM-001/telemetry", "{invalid", qos=1).wait_for_publish(5)
            for _ in range(100):
                if client.get("/api/health").json()["invalid_messages"] == previous_invalid + 1:
                    break
                time.sleep(.05)
            else:
                raise AssertionError("Malformed MQTT packet was not counted")
            assert client.get("/api/telemetry/history").json()["readings"] == history
        finally:
            publisher.disconnect()
            publisher.loop_stop()
        print("PASS: simulator and malformed payload through real MQTT, history and offline state verified")


async def run(database):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    os.environ.update(MQTT_HOST="127.0.0.1", MQTT_PORT=str(port), MQTT_USE_TLS="false",
                      MQTT_USERNAME="", MQTT_PASSWORD="", MQTT_SIMULATOR_USERNAME="",
                      MQTT_SIMULATOR_PASSWORD="", TELEMETRY_DB_PATH=str(database))
    broker = Broker({
        "listeners": {"default": {"type": "tcp", "bind": f"127.0.0.1:{port}"}},
        "plugins": {
            "amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
        },
    })
    await broker.start()
    try:
        await asyncio.to_thread(verify)
    finally:
        await broker.shutdown()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        asyncio.run(run(Path(directory) / "smoke.sqlite3"))
