"""Exercise the configured Windows Mosquitto and real application stack."""
import argparse
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from queue import Queue
from urllib.request import urlopen

import httpx
import paho.mqtt.client as mqtt
from dotenv import dotenv_values
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
MOSQUITTO = Path(r"C:\Program Files\Mosquitto\mosquitto.exe")
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
API = "http://127.0.0.1:8000"


def wait_for(check):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            result = check()
            if result:
                return result
        except (OSError, httpx.TransportError):
            pass
        time.sleep(.1)
    raise AssertionError("Timed out waiting for integration state")


@contextmanager
def process(command, log, env):
    with log.open("w+", encoding="utf-8") as output:
        proc = subprocess.Popen(command, cwd=ROOT, env=env, stdout=output,
                                stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            yield proc
        except Exception:
            output.seek(0)
            print(output.read()[-4000:], file=sys.stderr)
            raise
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(5)


def listening(host, port):
    with socket.create_connection((host, port), timeout=.5):
        return True


@contextmanager
def client(username=None, password=None, *, port, host="127.0.0.1", expected=0):
    result = Queue()
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)
    if username:
        c.username_pw_set(username, password)
    c.on_connect = lambda *args: result.put(args[3].value)
    c.connect(host, port)
    c.loop_start()
    try:
        actual = result.get(timeout=6)
        allowed = expected if isinstance(expected, tuple) else (expected,)
        assert actual in allowed, f"Unexpected MQTT connection result {actual} for {username}"
        yield c
    finally:
        c.disconnect()
        c.loop_stop()


def subscribe(c, topics, expected):
    result = Queue()
    c.on_subscribe = lambda *args: result.put([code.value for code in args[3]])
    c.subscribe(topics)
    assert result.get(timeout=5) == expected


def publish(c, topic, payload, expected):
    result = Queue()
    c.on_publish = lambda *args: result.put(args[3].value)
    c.publish(topic, payload, qos=1)
    actual = result.get(timeout=5)
    allowed = expected if isinstance(expected, tuple) else (expected,)
    assert actual in allowed, f"Unexpected PUBACK {actual} for {topic}"


@contextmanager
def browser(tmp, env, api=API):
    profile = tmp / "chrome"
    command = [str(CHROME), "--headless", "--disable-gpu", "--remote-debugging-port=0",
               f"--user-data-dir={profile}", "--no-first-run", api + "/overview"]
    with process(command, tmp / "browser.log", env):
        port = wait_for(lambda: (profile / "DevToolsActivePort").read_text().splitlines()[0])
        def page_socket():
            with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as response:
                return next((item["webSocketDebuggerUrl"] for item in json.load(response)
                             if item["url"].startswith(api)), None)
        with connect(wait_for(page_socket)) as ws:
            def text():
                ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                                    "params": {"expression": "document.body.innerText", "returnByValue": True}}))
                while True:
                    message = json.loads(ws.recv(timeout=5))
                    if message.get("id") == 1:
                        return message["result"]["result"].get("value", "")
            yield text


def free_port(host="127.0.0.1"):
    with socket.socket() as listener:
        listener.bind((host, 0))
        return listener.getsockname()[1]


def isolated_broker_config(tmp, lan=None):
    local_port = free_port()
    lan_port = free_port(lan) if lan else None
    text = (ROOT / "broker" / "mosquitto.conf").read_text(encoding="utf-8")
    lines = []
    for line in text.splitlines():
        if not line.startswith("listener "):
            lines.append(line)
        elif line.split()[-1] == "127.0.0.1":
            lines.append(f"listener {local_port} 127.0.0.1")
        elif lan:
            lines.append(f"listener {lan_port} {lan}")
    config = tmp / "mosquitto.conf"
    config.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return config, local_port, lan_port


def run(tmp, isolated=False):
    backend = dotenv_values(ROOT / ".env")
    simulator = dotenv_values(ROOT / ".env.simulator")
    header = (ROOT / "firmware/fieldlink_esp32/secrets.h").read_text()
    lan = re.search(r'MQTT_HOST\[\] = "([^"]+)"', header)[1]
    lan_port = int(re.search(r'MQTT_PORT\s*=\s*(\d+)', header)[1])
    port = int(backend["MQTT_PORT"])
    assert backend["MQTT_HOST"] == "127.0.0.1" and (port, lan_port) == (18883, 1883)
    assert re.search(r'MQTT_USERNAME\[\]\s*=\s*"esp32_001"', header)
    assert re.search(r'DEVICE_ID\[\]\s*=\s*"ESP32-001"', header)
    assert re.search(r'INA219_WIRING_VERIFIED\s*=\s*false', header)
    esp_password = re.search(r'MQTT_PASSWORD\[\] = "([^"]+)"', header)[1]
    backend_pair = (backend["MQTT_USERNAME"], backend["MQTT_PASSWORD"])
    sim_pair = (simulator["MQTT_USERNAME"], simulator["MQTT_PASSWORD"])
    assert backend_pair[0] == "iot_backend" and sim_pair[0] == "iot_simulator"
    env = dict(os.environ, **{key: value for key, value in backend.items() if value is not None})
    env.pop("MQTT_SIMULATOR_USERNAME", None)
    env.pop("MQTT_SIMULATOR_PASSWORD", None)
    env["TELEMETRY_DB_PATH"] = str(tmp / "integration.sqlite3")
    config = ROOT / "broker/mosquitto.conf"
    web_port = 8000
    if isolated:
        config, port, lan_port = isolated_broker_config(tmp, lan)
        env["MQTT_PORT"] = str(port)
        web_port = free_port()
    api = f"http://127.0.0.1:{web_port}"
    mosquitto = [str(MOSQUITTO), "-c", str(config), "-v"]
    for host, listener_port in (("127.0.0.1", port), (lan, lan_port)):
        try:
            listening(host, listener_port)
        except OSError:
            continue
        raise AssertionError(f"Port {listener_port} already in use at {host}")
    physical = "devices/ESP32-001"
    simulated = "devices/ESP32-SIM-001"
    with process(mosquitto, tmp / "broker.log", env) as broker:
        wait_for(lambda: listening("127.0.0.1", port))
        wait_for(lambda: listening(lan, lan_port))
        assert broker.poll() is None
        print(f"PASS: Mosquitto configuration, password and ACL loaded; 127.0.0.1:{port} and {lan}:{lan_port} simultaneously", flush=True)
        with client(port=port, expected=(134, 135)):
            pass
        with client(backend_pair[0], "invalid-test-password", port=port, expected=(134, 135)):
            pass
        with client(host=lan, port=lan_port, expected=(134, 135)):
            pass
        with client("esp32_001", "invalid-test-password", host=lan, port=lan_port, expected=(134, 135)):
            pass
        with client(*backend_pair, port=port) as backend_probe:
            subscribe(backend_probe, [("devices/+/telemetry", 1), ("devices/+/status", 1)], [1, 1])
            publish(backend_probe, f"{simulated}/telemetry", "{}", 135)
        with client(*sim_pair, port=port) as simulator_probe:
            publish(simulator_probe, f"{simulated}/telemetry", "{}", (0, 16))
            publish(simulator_probe, f"{simulated}/status", '{"status":"online"}', (0, 16))
            publish(simulator_probe, f"{physical}/telemetry", "{}", 135)
            publish(simulator_probe, f"{physical}/status", '{"status":"online"}', 135)
        with client("esp32_001", esp_password, port=lan_port, host=lan) as physical_probe:
            publish(physical_probe, f"{physical}/telemetry", "{}", (0, 16))
            publish(physical_probe, f"{physical}/status", '{"status":"online"}', (0, 16))
            publish(physical_probe, f"{simulated}/telemetry", "{}", 135)
            publish(physical_probe, "devices/UNRELATED/status", '{"status":"online"}', 135)
        print("PASS: anonymous and wrong password rejected; backend subscribe/read-only; simulator and ESP32 topic isolation", flush=True)

        app = [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(web_port)]
        with process(app, tmp / "backend.log", env), httpx.Client(base_url=api, timeout=2) as http:
            wait_for(lambda: http.get("/api/health").json()["mqtt_connected"])
            with connect(f"ws://127.0.0.1:{web_port}/ws") as ws, browser(tmp, env, api) as page_text:
                assert json.loads(ws.recv(timeout=5))["type"] == "snapshot"
                simulator_cmd = [sys.executable, "tools/mqtt_simulator.py", "--interval", "1", "--count", "3"]
                with process(simulator_cmd, tmp / "simulator.log", env) as sender:
                    wait_for(lambda: http.get("/api/devices/ESP32-SIM-001").json().get("status") == "online")
                    wait_for(lambda: "ESP32-SIM-001" in page_text() and "SIMULATED" in page_text())
                    assert sender.wait(timeout=12) == 0
                readings = wait_for(lambda: http.get("/api/telemetry/history").json()["readings"])
                assert len(readings) == 3 and all(row["payload"]["simulated"] for row in readings)
                seen = set()
                while len(seen) < 3:
                    event = json.loads(ws.recv(timeout=5))
                    if event["type"] == "telemetry":
                        seen.add(event["message"]["payload"]["sequence_number"])
                assert seen == {1, 2, 3}
                wait_for(lambda: http.get("/api/devices/ESP32-SIM-001").json().get("status") == "offline")
                assert http.get("/api/messages/latest").json()["messages_received"] == 3
                def rendered():
                    page = page_text()
                    return all(value in page for value in ("ESP32-SIM-001", "SIMULATED", "Offline", "Unavailable"))
                wait_for(rendered)
                with client(*sim_pair, port=port) as bad:
                    publish(bad, f"{simulated}/telemetry", "{invalid", 0)
                wait_for(lambda: http.get("/api/health").json()["invalid_messages"] == 1)
                assert http.get("/api/telemetry/history").json()["readings"] == readings
                print("PASS: real simulator -> Mosquitto -> Uvicorn -> SQLite/REST -> WebSocket and Chromium dashboard; offline and invalid count verified", flush=True)

            broker.terminate()
            broker.wait(8)
            wait_for(lambda: not http.get("/api/health").json()["mqtt_connected"])
            with process(mosquitto, tmp / "broker-restart.log", env):
                wait_for(lambda: http.get("/api/health").json()["mqtt_connected"])
                with process(simulator_cmd, tmp / "simulator-reconnect.log", env) as sender:
                    assert sender.wait(timeout=12) == 0
                wait_for(lambda: http.get("/api/messages/latest").json()["messages_received"] == 6)
                print("PASS: existing FastAPI MQTT session reconnected and resubscribed after broker restart", flush=True)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated", action="store_true", help="Use temporary ports and preserve active listeners")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ediii-windows-") as directory:
        run(Path(directory), args.isolated)
