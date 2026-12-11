# EDIII / Fieldlink

Fieldlink receives ESP32 telemetry over MQTT and streams it from FastAPI to a browser over WebSocket. Valid readings also persist in SQLite. The [hardware baseline](EDIII_HARDWARE_BASELINE_V2.md) describes the USB power bank, MPU6050, and INA219 wiring. See the [telemetry contract](docs/telemetry-baseline-v1.md) and [ESP32 setup](firmware/fieldlink_esp32/README.md).

## Windows setup

Use Python 3.12 and Mosquitto 2.1.4. Open PowerShell in the repository root. For a new checkout:

```powershell
Set-Location 'C:\Btech\EDI 1\EDIII'
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
Get-NetIPAddress -InterfaceAlias 'Wi-Fi' -AddressFamily IPv4 | Select-Object IPAddress, PrefixLength
```

For a new password file only, use the first command below. With an existing file, keep its credentials and omit the first command. Mosquitto prompts for credentials without placing them on the command line.

```powershell
& 'C:\Program Files\Mosquitto\mosquitto_passwd.exe' -c broker/passwd iot_backend
& 'C:\Program Files\Mosquitto\mosquitto_passwd.exe' broker/passwd iot_simulator
& 'C:\Program Files\Mosquitto\mosquitto_passwd.exe' broker/passwd esp32_001
```

Put the backend password in ignored `.env`. Create ignored `.env.simulator` with `MQTT_USERNAME=iot_simulator` and `MQTT_PASSWORD` set to the simulator password. The simulator shares host, port and TLS settings from `.env`. For a separate simulator environment, `MQTT_SIMULATOR_USERNAME` and `MQTT_SIMULATOR_PASSWORD` override its local credential file. The backend never reads that file.

The existing Windows Mosquitto service can keep using loopback port 1883. Run the following in three PowerShell windows, each in the repository root. Stop each foreground process with Ctrl+C, starting with the simulator so it can send offline status.

```powershell
# Terminal 1
& 'C:\Program Files\Mosquitto\mosquitto.exe' -c broker/mosquitto.conf -v

# Terminal 2
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# Terminal 3
.\.venv\Scripts\python.exe tools/mqtt_simulator.py --interval 1 --count 5
```

Open http://127.0.0.1:8000. Remove `--count 5` for a continuous simulator. Use `/api/health` to check the broker and `/api/telemetry/history` to inspect stored telemetry. SQLite defaults to `data/telemetry.sqlite3` and can be set with `TELEMETRY_DB_PATH`.

## Loopback and ESP32 LAN connections

The backend and simulator connect to `127.0.0.1:18883`. The ESP32 connects to the broker's Wi-Fi listener at `10.101.122.194:1883`. Recheck the Wi-Fi address when the network changes and update both the second listener and the ignored firmware header. Broker password and ACL paths are relative to the PowerShell working directory. See the [broker setup](broker/README.md).

A same-host LAN-IP test confirms binding and authentication from Windows. A separate device may still be blocked by Windows Firewall or Wi-Fi client isolation. Where permitted, an administrator can enable inbound TCP 1883 for Mosquitto on the trusted Private profile, restricted to the Wi-Fi interface and the ESP32 IP or local subnet. Keep the dashboard bound to loopback. Use plaintext MQTT only on a trusted LAN.

For an existing cloud broker use its host and TLS port, and set `MQTT_USE_TLS=true` in `.env`. The temporary connectivity sketch has its own TLS profile. The development sketch documented here uses local LAN MQTT.

## Home and workspaces

The canonical Fieldlink site opens at `/` with the redesigned landing page. Select **Open dashboard** for Overview, or open `/overview` directly. The compatibility URLs `/?workspace=overview` and `/telemetry` open Overview and Live Monitor.

## RACT and Data Explorer

The dashboard adds Live Monitor, Motion Analysis, RACT Lab, and Data Explorer. Keep the project broker and backend running as above, then visit http://127.0.0.1:8000/ract. Use **Finalize partial blocks** to verify a short capture. The existing simulator sends unavailable motion fields, and its original MQTT bytes can still be archived. The seeded benchmark panel is explicitly synthetic.

RACT runs post-ingest. The reported savings compare representations and do not measure the original ESP32 uplink, its energy, or the on-disk database. See the [architecture](docs/ract-architecture.md), [packet specification](docs/ract-packet-spec.md), [benchmark method](docs/ract-benchmark-methodology.md), and [export guide](docs/insurer-data-integration.md).

## Verification

With the project processes stopped, run:

```powershell
.\.venv\Scripts\python.exe -m pip install httpx
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --check frontend/script.js
.\.venv\Scripts\python.exe tests/windows_mqtt_smoke.py
```

The Windows smoke test uses the permanent dual-listener configuration and installed Mosquitto and Chrome, an isolated SQLite database, and credentials already prepared for this checkout. It stops the processes it starts. The separate `tests/simulator_smoke.py` uses a test broker and requires `amqtt`.
