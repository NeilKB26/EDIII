# EDIII / Fieldlink Windows MQTT handoff

## Current status

The permanent repository configuration runs both authenticated listeners in one Mosquitto 2.1.4 process. FastAPI and the simulator use **127.0.0.1:18883**. The ESP32 uses **10.101.122.194:1883**. The existing automatic Windows Mosquitto service continued running on loopback port 1883 throughout the project broker startup, integration test, and restart. Its PID remained **26812**.

## Initial audit and problems

- Root was `C:\Btech\EDI 1\EDIII`. The installed Mosquitto and password utility were under `C:\Program Files\Mosquitto`. Wi-Fi IPv4 was `10.101.122.194/24`. Windows reported the Wi-Fi profile as **Public**.
- `broker/mosquitto.conf` referenced the previous Mac LAN address and absolute Mac credential paths. `broker/passwd` did not exist. The backend and physical device ACLs existed, and a simulator ACL was missing.
- `.env` existed with blank host, username, and password. The simulator reused the backend's MQTT settings. Neither the project `.venv` nor the development sketch's local secrets header existed.
- Initial Git status showed modified `.env.example`, `.gitignore`, README, backend config/device manager/main/MQTT/store, architecture and v2 docs, frontend script, and simulator. Untracked items were the previous software/firmware handoff, hardware baseline, baseline validator and schema, firmware directory, and tests directory. The existing work was preserved.
- During startup diagnostics, a pre-existing automatic `mosquitto` Windows service was found listening on `127.0.0.1:1883` and `[::1]:1883`. The project's broker reported an address-in-use error. No service startup settings were changed.

## Files changed or created

- Updated `broker/mosquitto.conf`, `broker/acl`, `.env.example`, `.gitignore`, and `tools/mqtt_simulator.py`.
- Updated `README.md`, `docs/architecture.md`, and `firmware/fieldlink_esp32/README.md`.
- Created `broker/README.md`, `tests/windows_mqtt_smoke.py`, and this report.
- Updated the ignored `.env` and created ignored `.env.simulator`, `broker/passwd`, `firmware/fieldlink_esp32/secrets.h`, and the Python 3.12 `.venv` with runtime/test dependencies.
- The FastAPI endpoints, existing MQTT service, SQLite schema, dashboard, telemetry baseline, and firmware sketch source were preserved during this repair. No commit or push was made.

## Broker, ACLs, and credentials

The repository config binds `127.0.0.1:18883` and `10.101.122.194:1883`, disables anonymous access, and loads `broker/passwd` and `broker/acl` relative to the repository working directory. Broker persistence is off, and `log_type all` is enabled. SQLite application history is independent of broker persistence. Both listeners use the same authentication and ACL configuration.

| Account | Permissions |
| --- | --- |
| `iot_backend` | Read `devices/+/telemetry` and `devices/+/status` |
| `iot_simulator` | Publish on `devices/ESP32-SIM-001/telemetry` and `devices/ESP32-SIM-001/status` |
| `esp32_001` | Publish on `devices/ESP32-001/telemetry` and `devices/ESP32-001/status` |

Each account received a distinct password generated from 36 random bytes. The installed `mosquitto_passwd -U` utility hashed the entries locally. Passwords were passed to the utility through the local ignored file, without command-line arguments or terminal output containing the values. Local client copies are in the ignored settings files. Git confirmed the credential paths are ignored and untracked.

## Client configuration

The backend uses the existing `MQTT_HOST`, `MQTT_PORT`, `MQTT_USERNAME`, `MQTT_PASSWORD`, and `MQTT_USE_TLS` settings from `.env`, with host `127.0.0.1`, port `18883`, and account `iot_backend`. The existing wildcard subscriptions are unchanged.

The simulator shares broker host, port and TLS settings, and reads its dedicated identity from ignored `.env.simulator`. Optional `MQTT_SIMULATOR_USERNAME` and `MQTT_SIMULATOR_PASSWORD` override the simulator's local credentials. The simulator retains baseline v1, null sensor fields, the simulated marker, and the finite `--count` option.

The development firmware's ignored header contains the LAN broker IP, port 1883, account `esp32_001`, and generated device credential. Device ID remains `ESP32-001`. Wi-Fi SSID and password remain placeholders. INA219 remains disabled until the series wiring and shunt are verified. The board was never flashed.

## Start and stop

Leave the existing Windows Mosquitto service running. Start the project components in three separate normal PowerShell windows.

```powershell
# Run this in each terminal
Set-Location 'C:\Btech\EDI 1\EDIII'

# Terminal 1
& 'C:\Program Files\Mosquitto\mosquitto.exe' -c broker/mosquitto.conf -v

# Terminal 2
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# Terminal 3
.\.venv\Scripts\python.exe tools/mqtt_simulator.py --interval 1 --count 5
```

Open http://127.0.0.1:8000. Ctrl+C stops foreground processes. Stop the simulator first so it can publish offline status. For a repeatable smoke test, stop all three project processes first and run `.\.venv\Scripts\python.exe tests/windows_mqtt_smoke.py`. The smoke test starts the permanent repository configuration directly and tests both project listeners.

## Verification results

| Scope | Actual result |
| --- | --- |
| Code-level tests | All 3 Python tests passed with the project `.venv`. JavaScript syntax and Git whitespace checks passed. |
| Permanent Mosquitto dual configuration | Both listeners opened simultaneously from `broker/mosquitto.conf`. The Windows service remained Running with the same PID and start time. |
| Authentication and ACLs | Anonymous and wrong-password attempts were rejected on both project listeners. The backend authenticated on loopback, subscribed successfully, and was denied publishing. The simulator authenticated on loopback and the ESP32 account authenticated via the laptop's Wi-Fi IP. Each published on its own topics and was denied tested cross-device writes. |
| Simulator integration on 18883 | The simulator went online before completion. Three baseline v1 packets reached Uvicorn, SQLite and the history API. WebSocket delivered sequences 1, 2 and 3. The message count reached 3 and finite simulator shutdown set the device offline. A malformed MQTT message increased the invalid count to 1 and left history unchanged. Headless Chrome displayed the simulated device, offline state and unavailable sensor readings. |
| Reconnect | Restarted the test broker while Uvicorn stayed running. Paho reconnected and re-subscribed. A second run raised the message count to 6. |
| Cleanup | Test processes stopped. Final port checks showed only the original service listening on 1883. The project listener at the Wi-Fi address on 1883 and project ports 18883 and 8000 were closed after testing. No test Chrome process remained. |
| Physical hardware | Remote Wi-Fi client connectivity, firmware upload, sensor readings, and physical Last Will behavior remain untested. |

## Firewall, limitations, and next milestone

No Windows Firewall rules, network profile, or router settings were changed. Wi-Fi currently uses the Public profile. Same-host Wi-Fi-IP authentication does not prove traffic from a separate ESP32 can reach the laptop. A trusted Private network may require an administrator-approved inbound TCP 1883 rule limited to Mosquitto on that Wi-Fi interface and the ESP32 IP or trusted subnet. Some Wi-Fi networks also block client-to-client traffic.

Fill in the real Wi-Fi credentials in the ignored firmware header, verify the current LAN address and firewall scope, and bench-test the separate ESP32 development sketch. Confirm `ESP32-001` status, motion readings, and disconnect behavior. Check INA219 series wiring against a reference meter before enabling USB input power telemetry.
