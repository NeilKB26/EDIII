"""Exercise an isolated RACT web instance against the running Windows broker."""
import argparse
import base64
import json
import os
import socket
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from urllib.request import urlopen
from uuid import uuid4

import httpx
from dotenv import dotenv_values
from websockets.sync.client import connect

from windows_mqtt_smoke import CHROME, MOSQUITTO, ROOT, isolated_broker_config, listening, process, wait_for


def main(tmp, screenshot_dir, landing_dir=None, isolated=False):
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    configuration = {key: value for key, value in dotenv_values(ROOT / ".env").items() if value is not None}
    env = dict(os.environ, **configuration)
    env.update(TELEMETRY_DB_PATH=str(tmp / "isolated.sqlite3"), MQTT_CLIENT_ID="ract-smoke-"+uuid4().hex,
               RACT_BLOCK_SIZE="3", RACT_TIMEOUT_SECONDS="4")
    app = [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(port)]
    with ExitStack() as stack:
        if isolated:
            config, mqtt_port, _ = isolated_broker_config(tmp)
            env["MQTT_PORT"] = str(mqtt_port)
            stack.enter_context(process([str(MOSQUITTO), "-c", str(config)], tmp / "broker.log", env))
            wait_for(lambda: listening("127.0.0.1", mqtt_port))
        stack.enter_context(process(app, tmp / "backend.log", env))
        http = stack.enter_context(httpx.Client(base_url=origin, timeout=2))
        wait_for(lambda: http.get("/api/health").json()["mqtt_connected"])
        profile = tmp / "chrome"
        chrome = [str(CHROME), "--headless", "--disable-gpu", "--remote-debugging-port=0",
                  f"--user-data-dir={profile}", "--window-size=1440,1000", origin + "/ract"]
        with process(chrome, tmp / "chrome.log", env):
            debug = wait_for(lambda: (profile / "DevToolsActivePort").read_text().splitlines()[0])
            def tabs():
                with urlopen(f"http://127.0.0.1:{debug}/json/list", timeout=2) as response:
                    return next((row["webSocketDebuggerUrl"] for row in json.load(response)
                                 if row["url"].startswith(origin)), None)
            with connect(wait_for(tabs)) as ws:
                command_id = 0
                def command(method, **params):
                    nonlocal command_id
                    command_id += 1
                    ws.send(json.dumps({"id": command_id, "method": method, "params": params}))
                    while True:
                        message = json.loads(ws.recv(timeout=6))
                        if message.get("id") == command_id:
                            if "error" in message:
                                raise RuntimeError(message["error"])
                            return message["result"]
                def js(expression):
                    result = command("Runtime.evaluate", expression=expression, returnByValue=True)
                    if "exceptionDetails" in result:
                        raise AssertionError(result["exceptionDetails"])
                    return result["result"].get("value")
                def text(selector):
                    return js(f"document.querySelector({selector!r})?.innerText || ''")
                wait_for(lambda: "Synthetic benchmark" in text("body"))
                wait_for(lambda: "stationary" in text("#studio-benchmarks"))
                simulator = [sys.executable, "tools/mqtt_simulator.py", "--count", "3", "--interval", ".25"]
                with process(simulator, tmp / "simulator.log", env) as sender:
                    assert sender.wait(timeout=10) == 0
                wait_for(lambda: http.get("/api/ract/summary?device_id=ESP32-SIM-001").json()["verified"] == 1)
                wait_for(lambda: js("Boolean(document.querySelector('#studio-device option[value=ESP32-SIM-001]'))"))
                js("""document.querySelector('#studio-device').value='ESP32-SIM-001';
                      document.querySelector('#studio-device').dispatchEvent(new Event('change'))""")
                wait_for(lambda: "ESP32-SIM-001" in text("#studio-blocks"))
                js("document.querySelector('#studio-blocks [data-block]').click()")
                wait_for(lambda: "MQTT bytes exact" in text("#studio-inspection"))
                wait_for(lambda: "Unavailable" in text("#studio-channel-detail"))
                js("document.querySelector('#studio-original').click()")
                wait_for(lambda: "fieldlink.baseline.v1" in text("#studio-channel-detail"))
                if screenshot_dir:
                    screenshot_dir.mkdir(parents=True, exist_ok=True)
                    jpeg = command("Page.captureScreenshot", format="png")
                    (screenshot_dir / "ract-lab.png").write_bytes(base64.b64decode(jpeg["data"]))
                # Review narrow layout and reduced motion on the overview.
                command("Emulation.setDeviceMetricsOverride", width=390, height=850,
                        deviceScaleFactor=1, mobile=True)
                command("Emulation.setEmulatedMedia", features=[{"name":"prefers-reduced-motion","value":"reduce"}])
                command("Page.navigate", url=origin + "/overview")
                wait_for(lambda: js("Boolean(document.querySelector('.studio-car-body'))"))
                assert js("getComputedStyle(document.querySelector('.studio-car-body')).animationName") == "none"
                assert js("document.documentElement.scrollWidth <= innerWidth + 1")
                wait_for(lambda: "SIMULATED" in text("body"))
                command("Page.navigate", url=origin + "/live")
                wait_for(lambda: "No measurements for this selection" in text("#studio-motion-chart"))
                js("""FieldlinkStudio.onTelemetry({message:{device_id:'ESP32-SIM-001',
                    received_at:new Date().toISOString(),payload:{sequence_number:100,uptime_ms:10000,
                    accel_x_m_s2:1,accel_y_m_s2:2,accel_z_m_s2:3}}});
                    FieldlinkStudio.onTelemetry({message:{device_id:'ESP32-SIM-001',
                    received_at:new Date(Date.now()+1000).toISOString(),payload:{sequence_number:101,
                    uptime_ms:11000,accel_x_m_s2:2,accel_y_m_s2:3,accel_z_m_s2:4}}});""")
                wait_for(lambda: js("Boolean(document.querySelector('#studio-motion-chart path[d*=\"L\"]'))"))
                js("document.querySelector('#studio-pause').click()")
                assert "Resume live" in text("#studio-pause")
                if landing_dir:
                    from landing_browser_checks import check_landing
                    check_landing(command, js, text, origin, simulator, env, tmp, landing_dir)
                physical = http.get("/api/ract/summary?device_id=ESP32-001").json()
                print("PASS: Chromium lab, verified API data, original MQTT, simulator labels, nullable motion, mobile and reduced motion")
                print(f"Physical ESP32 blocks observed in isolated test: {physical['verified']}")
                if physical["verified"]:
                    print("Physical ESP32 sample frames:",physical["samples"])
                try:
                    command("Browser.close")
                except Exception:
                    pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--landing-screenshots", type=Path)
    parser.add_argument("--isolated", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="fieldlink-ract-browser-") as folder:
        main(Path(folder), args.screenshots, args.landing_screenshots, args.isolated)
