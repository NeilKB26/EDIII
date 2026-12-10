# ESP32 connectivity monitor — Milestone 1

Local FastAPI app receives MQTT telemetry and streams it to a small browser UI. The ESP32 talks only to the broker; the browser talks only to FastAPI. Device records appear only after an actual status or telemetry message.

## Run locally

From the project root (`/Users/abhishekfunde/Desktop/EDI`):

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
# Edit .env with broker host, port, credentials and TLS choice.
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open <http://localhost:8000>. FastAPI remains bound to loopback; the ESP32 connects only to MQTT. The MQTT broker has a separate LAN listener at the Mac's Wi-Fi IP.

## Broker setup

For EMQX Cloud, set `MQTT_HOST` to the deployment hostname, `MQTT_PORT` to its TLS port (typically 8883), credentials to a dedicated device/backend account, and `MQTT_USE_TLS=true`. TLS certificate verification is enabled by the backend. Create broker ACLs that allow publishing `devices/ESP32-001/{telemetry,status}` and subscribing to `devices/+/telemetry` and `devices/+/status`.

Create an account and start a cloud deployment at [EMQX Cloud](https://www.emqx.com/en/try?product=cloud). The account/deployment and broker credentials must be created by you; none are available in this workspace.

Local Mosquitto requires username/password authentication and a per-user topic ACL. `broker/mosquitto.conf` binds to the current private Wi-Fi IP only, disables anonymous access, and uses `broker/passwd` and `broker/acl`. The password file, `.env`, and `firmware_test/secrets.h` are local secrets excluded by `.gitignore`. Never add router port forwarding. If the Mac's Wi-Fi IP changes, update `broker/mosquitto.conf`, `.env` and `firmware_test/secrets.h` together, then restart the broker/backend.

Start Mosquitto in its own terminal from the project root:

```sh
/opt/homebrew/opt/mosquitto/sbin/mosquitto -c broker/mosquitto.conf -v
```

The current local `.env` configures the backend for authenticated MQTT at the Mac's private Wi-Fi IP, port 1883, with TLS off for trusted local-network testing only. The backend and ESP32 use different accounts. The ESP32 account can publish only to `devices/ESP32-001/{telemetry,status}`; the backend account can read the wildcard telemetry/status topics. The separate cloud config remains in `.env.example` and `secrets.example.h`.

## Automated simulated device

With the broker and backend running, start a separate terminal in the project root:

```sh
.venv/bin/python tools/mqtt_simulator.py --interval 5
```

This publishes `ESP32-SIM-001`, marked `simulated` in both the UI and payload. It tests the software MQTT pipeline only and is not physical ESP32 evidence. Stop with Ctrl+C; the simulator publishes offline status and its Last Will covers unexpected disconnects.

## ESP32 connectivity sketch

`firmware_test/secrets.h` is the ignored local configuration included by the sketch. Enter the trusted Wi-Fi SSID/password there. The local profile is currently selected and uses the generated device credentials plus the Mac LAN IP. This local profile uses plaintext MQTT only on the trusted private Wi-Fi; do not use it on public Wi-Fi. For cloud, switch the profile macro to `MQTT_PROFILE_CLOUD`, add the cloud device credentials and trusted broker CA certificate, and keep TLS verification enabled. The sketch uses `ESP32-001`, retained online status, QoS 1 offline Last Will, periodic telemetry with actual Wi-Fi RSSI and uptime, and automatic Wi-Fi/MQTT reconnection. It does not create sensor readings. It is a temporary connectivity sketch and does not replace production firmware.

Arduino CLI 1.x and ESP32 core 2.0.17 are installed in the ignored `.arduino-cli/` project directory. After entering Wi-Fi credentials in `firmware_test/secrets.h`, compile (compile only; this does not upload):

```sh
mkdir -p .arduino-cli/sketch/esp32_mqtt_test
cp firmware_test/esp32_mqtt_test.ino firmware_test/secrets.h .arduino-cli/sketch/esp32_mqtt_test/
/opt/homebrew/bin/arduino-cli --config-file .arduino-cli/arduino-cli.yaml lib install PubSubClient
/opt/homebrew/bin/arduino-cli --config-file .arduino-cli/arduino-cli.yaml compile --build-path .arduino-cli/build/output --fqbn esp32:esp32:esp32 .arduino-cli/sketch/esp32_mqtt_test
```

Arduino CLI 1.x and ESP32 core 2.0.17 are installed in the ignored `.arduino-cli/` project directory. After entering Wi-Fi credentials in `firmware_test/secrets.h`, compile (compile only; this does not upload):

```sh
mkdir -p .arduino-cli/sketch/esp32_mqtt_test
cp firmware_test/esp32_mqtt_test.ino firmware_test/secrets.h .arduino-cli/sketch/esp32_mqtt_test/
/opt/homebrew/bin/arduino-cli --config-file .arduino-cli/arduino-cli.yaml lib install PubSubClient
/opt/homebrew/bin/arduino-cli --config-file .arduino-cli/arduino-cli.yaml compile --build-path .arduino-cli/build/output --fqbn esp32:esp32:esp32 .arduino-cli/sketch/esp32_mqtt_test
```

Expected topics are `devices/ESP32-001/status` and `devices/ESP32-001/telemetry`. Backend subscriptions use `devices/+/status` and `devices/+/telemetry`. Online timeout defaults to 45 seconds and is configurable in `.env`.

## APIs

- `GET /api/health`
- `GET /api/devices`
- `GET /api/devices/{device_id}`
- `GET /api/messages/latest`
- WebSocket `/ws`

Data is in memory and clears when the backend restarts. Encrypted/binary payloads are shown raw; no AES-GCM format or key is assumed. The existing workspace was empty, so no hardware firmware was available to inspect or preserve. The test sketch does not include sensor reads or alter hardware algorithms.
