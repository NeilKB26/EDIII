# CODEX → CHATGPT PROJECT HANDOFF REPORT V3

## A. Summary

This task prepared the Mac for authenticated same-network ESP32 MQTT connectivity. Mosquitto binds only to the Mac's private Wi-Fi IP and requires credentials with separate backend/device ACLs. FastAPI stays loopback-bound. The temporary `ESP32-001` sketch has local and cloud profiles, reconnect logic and LWT. Both profiles compile for a classic ESP32. No physical board was attached; Wi-Fi, broker traffic, telemetry, hardware status transitions and upload are not tested.

## B. Files created or modified

- `broker/mosquitto.conf` — private-IP-only listener, anonymous disabled, password and ACL files configured.
- `broker/acl` — backend read-only wildcard telemetry/status access; device account can write only `ESP32-001` status and telemetry.
- `broker/passwd` — distinct password hashes for `iot_backend` and `esp32_001`; Git-ignored, mode 0600.
- `.env` — local backend broker credentials/configuration; Git-ignored, mode 0600.
- `.gitignore` — excludes generated secrets and Arduino CLI assets.
- `firmware_test/secrets.example.h` — local/cloud profile template and cloud CA placeholder.
- `firmware_test/secrets.h` — local private settings with generated device credentials; Wi-Fi SSID/password remain placeholders. Git-ignored, mode 0600.
- `firmware_test/esp32_mqtt_test.ino` — updated network profiles, reconnect loop, `ESP32-001`, online/offline status, retained QoS 1 LWT, periodic telemetry with uptime and measured RSSI.
- `README.md` — updated broker, secret, compile, cloud and local-network instructions.
- `.arduino-cli/` — ignored project-local CLI configuration, board core, PubSubClient and compile artifacts.
- `CODEX_TO_CHATGPT_HANDOFF_V3.md` — this report.

Earlier backend/frontend files were not changed. No production hardware firmware was present or overwritten.

## C. Broker and network configuration

Current Mac interface `en0`: `10.20.19.243`. Mosquitto listens on that exact private IP at TCP 1883. It is not bound to all interfaces; no router port forwarding was configured. Anonymous access is disabled. Password and ACL files are mode 0600. Backend connects as `iot_backend`; device connects as `esp32_001`. Backend ACL reads `devices/+/telemetry` and `devices/+/status`; device ACL writes only `devices/ESP32-001/telemetry` and `devices/ESP32-001/status`.

The local profile uses plaintext MQTT only on trusted private Wi-Fi. If the Mac IP changes, update `broker/mosquitto.conf`, `.env`, and `firmware_test/secrets.h` together. `.env.example` keeps cloud TLS settings. Cloud sketch mode uses `WiFiClientSecure.setCACert`; certificate verification is enabled and not bypassed. Cloud host, credentials and CA remain placeholders because no EMQX account/deployment was configured.

FastAPI listens only on `127.0.0.1:8000`. Automatic review rejected binding the unauthenticated web dashboard to `0.0.0.0`, which would expose its API on the LAN. The safer loopback binding was retained while MQTT alone is LAN accessible.

## D. Broker/backend test results

| Test | Result | Evidence |
|---|---|---|
| Mosquitto LAN bind | PASS | `lsof` showed `10.20.19.243:1883`; startup log showed that IPv4 listener. |
| Anonymous connection rejected | PASS | `mosquitto_sub` without credentials returned “Connection Refused: not authorised”; broker log showed CONNACK reason 5. |
| Backend authenticated MQTT connection | PASS | `/api/health` returned `mqtt_connected=true`, `mqtt_configured=true`, including after broker restart. |
| Wildcard backend subscriptions | PASS | Broker log showed `iot_backend` subscribed QoS 1 to `devices/+/telemetry` and `devices/+/status`. |
| ACL behavior | PARTIAL | ACL loaded; backend wildcard reads were granted; anonymous denial verified. Did not publish using device credentials to avoid creating a message that could be mistaken for physical ESP32 telemetry. Device publish authorization still needs board-level verification. |
| Website/backend local availability | PASS | FastAPI started on loopback and `/api/health` responded. Device registry remained empty without physical MQTT traffic. |

No simulator was run for this task. The prior simulator pipeline is not evidence of physical connectivity.

## E. Firmware build results

Arduino CLI 1.6.0, Espressif ESP32 Arduino core 2.0.17 and PubSubClient 2.8.0 were installed under ignored `.arduino-cli/`.

| Test | Result | Evidence |
|---|---|---|
| Local-profile compile | PASS | FQBN `esp32:esp32:esp32`; 863,897 bytes (65%) flash and 45,732 bytes (13%) global RAM. Wi-Fi placeholders compile, but credentials are not validated. |
| Cloud-profile compile | PASS | 864,065 bytes (65%) flash and 45,732 bytes (13%) global RAM. Host, account and CA are placeholders; this does not prove live TLS or CA validity. |
| Cloud TLS verification code | PASS (compile only) | `WiFiClientSecure.setCACert(BROKER_CA_CERT)`; no insecure TLS setting. |
| Board/port identification | NOT TESTED / unavailable | CLI listed Bluetooth/audio and debug-console serial ports, no ESP32. |
| Upload | NOT TESTED | No board detected; no upload attempted. |

The initial ESP32 core 4.0.0 installation downloaded multiple chip-family toolchains and failed for lack of disk space. Its generated partial `tools` cache was removed, freeing space. Stable core 2.0.17 then installed. Compilation first hit an unwritable default cache path; specifying a project-local `--build-path` fixed that. The first compile found an unterminated raw-string macro; a cloud-profile compile then exposed a missing semicolon. Both were fixed and both profiles compile. No screenshots were captured; compile output and broker logs are the evidence.

## F. Physical ESP32 connectivity results

| Physical test | Result | Notes |
|---|---|---|
| ESP32 Wi-Fi connection | NOT TESTED | No board connected; local ignored `secrets.h` still needs Wi-Fi SSID/password entered. |
| Authenticated Mosquitto connection | NOT TESTED | Broker accounts configured; no hardware client observed. |
| ESP32-001 online/status received | NOT TESTED | No physical messages received. |
| Website shows ESP32-001 online | NOT TESTED | No physical evidence. |
| Actual telemetry and count/last-seen updates | NOT TESTED | No hardware telemetry. |
| Disconnect/LWT offline | NOT TESTED | LWT code compiled, not exercised on hardware. |
| Reconnect restores online | NOT TESTED | Not exercised on hardware. |

## G. Errors, limitations and safety notes

- Local Wi-Fi SSID/password must be entered privately in ignored `firmware_test/secrets.h`; do not send them in chat or commit them.
- Current Mac IP is `10.20.19.243`, which can change.
- No physical ESP32 serial port was detected. Upload remains pending.
- EMQX Cloud account/host/device CA are not configured.
- Device write ACL was not actively tested; confirm it with the physical board.
- Automatic review rejected a `mosquitto_sub -P` command that would place a password in process arguments. No such secret-bearing command ran; backend health and broker logs independently confirmed its authenticated connection.
- Automatic review rejected exposing the unauthenticated web UI to the LAN; FastAPI stays on loopback.
- No screenshots or physical device logs exist.

## H. Commands

Working directory: `/Users/abhishekfunde/Desktop/EDI`.

Start Mosquitto:

```sh
/opt/homebrew/opt/mosquitto/sbin/mosquitto -c broker/mosquitto.conf -v
```

Start website/backend in a separate terminal:

```sh
.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open `http://localhost:8000`. Before compile/upload, enter Wi-Fi credentials locally in ignored `firmware_test/secrets.h`.

Compile the local profile (compile only):

```sh
mkdir -p .arduino-cli/sketch/esp32_mqtt_test
cp firmware_test/esp32_mqtt_test.ino firmware_test/secrets.h .arduino-cli/sketch/esp32_mqtt_test/
/opt/homebrew/bin/arduino-cli --config-file .arduino-cli/arduino-cli.yaml lib install PubSubClient
/opt/homebrew/bin/arduino-cli --config-file .arduino-cli/arduino-cli.yaml compile --build-path .arduino-cli/build/output --fqbn esp32:esp32:esp32 .arduino-cli/sketch/esp32_mqtt_test
```

For cloud profile, select `MQTT_PROFILE_CLOUD` in `secrets.h`, set the cloud hostname/account/CA, copy the header to the staging folder, and compile with the same command. Upload only after the attached board and port are positively identified; this task did not upload.

## I. Exact next action

Connect the physical ESP32 to the Mac by USB and enter the trusted Wi-Fi SSID/password locally in `firmware_test/secrets.h`. Then identify its serial port and board, upload this temporary sketch only, and verify `ESP32-001` online, live telemetry, offline/LWT on disconnect, and online after reconnect. The production firmware has not been modified.
