# EDIII / Fieldlink software and firmware handoff

## 1. Starting point and audit

At the start of this change, FastAPI, the Paho MQTT client, the device registry, WebSocket delivery, and the Fieldlink dashboard provided a connectivity prototype. The temporary ESP32 sketch and Python simulator published different unversioned connectivity payloads. The backend displayed incoming payloads and tracked device state in memory. Experimental telemetry v2 used a separate quantized-motion envelope. Its decoder and SQLite store were disconnected from MQTT ingestion.

Git status already contained edits to README.md, docs/architecture.md, docs/telemetry-contract-v2.md and frontend/script.js, plus the new EDIII_HARDWARE_BASELINE_V2.md. Those USB power bank changes were carried forward. The original connectivity sketch was preserved.

## 2. Files and implementation

| Area | Created or updated | Result |
| --- | --- | --- |
| Firmware | `firmware/fieldlink_esp32/{fieldlink_esp32.ino,secrets.example.h,README.md}` | Separate classic ESP32 target with configurable I2C, Wi-Fi, MQTT, device ID, sampling and publish intervals |
| Validation and MQTT | `backend/{telemetry_baseline,mqtt_client,device_manager}.py` | Validates baseline v1 and accepts legacy connectivity messages. Persists valid readings before updating state or broadcasting. Counts malformed messages |
| Storage and HTTP | `backend/{telemetry_store,config,main}.py`, `.env.example`, `.gitignore` | Adds baseline storage to the existing SQLite store, closes connections explicitly, and exposes filtered, cursor-based history. Preserves existing endpoint paths |
| UI | `frontend/script.js` | Firmware version, sensor availability, live motion and USB measurements, invalid count, latest reception, and recent stored telemetry |
| Simulator | `tools/mqtt_simulator.py` | Publishes marked baseline v1 with null sensor fields. Optional count permits repeatable smoke runs |
| Docs and tests | `README.md`, `docs/{architecture,telemetry-baseline-v1,telemetry-contract-v2}.md`, `tests/{test_baseline,simulator_smoke}.py` | Windows setup, exact protocol, direct callback tests, and a loopback MQTT smoke test |

## 3. Firmware and hardware

The development sketch acquires accelerometer values in m/s² and gyroscope values in rad/s. Acceleration includes gravity. The INA219 provides USB input volts and milliamps and calculates watts at the monitored load. It stays disabled by default. Verify series shunt routing and 0.1-ohm calibration before enabling its readings. Missing sensors publish nulls and are probed again periodically.

The firmware retries Wi-Fi and MQTT, publishes retained online status, and configures a retained QoS 1 offline Last Will. PubSubClient application publishes use QoS 0. Uptime uses the ESP32 monotonic timer, and sequence numbers count publish attempts and reset on reboot. See the [hardware baseline](EDIII_HARDWARE_BASELINE_V2.md) and [firmware instructions](firmware/fieldlink_esp32/README.md).

## 4. Backend and frontend behavior

The existing Paho client subscribes to the configured wildcard topics. The baseline validator checks topic identity, field types, sensor availability and simulator markers. On a valid telemetry message, the same storage class writes a baseline row, the same registry updates online state and latest readings, and the existing WebSocket manager sends the update. A rejected message increments the invalid count without changing device state or history. Status messages and the existing stale-device timer manage online and offline state.

The dashboard keeps its white/orange/black design and three views. REST supplies the initial state and periodic recovery, and WebSockets drive live updates. Numeric zero is displayed as a reading when valid. Null and missing values display as Unavailable. Simulator IDs are visibly labeled.

Existing REST endpoints remain available. New history endpoint is `GET /api/telemetry/history?device_id=ESP32-001&limit=100&before_id=123`. Health and WebSocket snapshots include invalid_messages, and rejected packets trigger a WebSocket invalid event. Device state and counters are session-local. SQLite history persists across backend restarts.

## 5. MQTT topics and exact payload

Default physical topics are `devices/ESP32-001/telemetry` and `devices/ESP32-001/status`. The simulator defaults to `ESP32-SIM-001` on the same topic pattern. Status uses retained `{"status":"online"}` or `{"status":"offline"}`. The exact [baseline v1 JSON fields and units](docs/telemetry-baseline-v1.md) are the current integration contract. The JSON below is a valid first packet with both sensors unavailable.

```json
{
  "schema": "fieldlink.baseline.v1",
  "device_id": "ESP32-001",
  "simulated": false,
  "sequence_number": 1,
  "uptime_ms": 5000,
  "firmware_version": "1.0.0",
  "wifi_rssi_dbm": -60,
  "sensors": {"mpu6050": false, "ina219": false},
  "accel_x_m_s2": null,
  "accel_y_m_s2": null,
  "accel_z_m_s2": null,
  "gyro_x_rad_s": null,
  "gyro_y_rad_s": null,
  "gyro_z_rad_s": null,
  "usb_input_voltage_v": null,
  "usb_input_current_ma": null,
  "usb_input_power_w": null
}
```

Experimental telemetry v2 remains isolated from the live MQTT ingest path.

## 6. Install and run

Follow the [Windows setup in README](README.md). Use Python 3.12 and install requirements.txt. Uvicorn serves the dashboard on loopback. Configure .env and a reachable MQTT broker, including device and backend ACLs. For firmware, install the Espressif ESP32 core, PubSubClient, ArduinoJson 7, Adafruit MPU6050, Adafruit INA219, Adafruit BusIO, and Adafruit Unified Sensor. Copy the local secrets template before compiling.

```powershell
.venv\Scripts\python.exe -m pip install httpx amqtt
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe tests/simulator_smoke.py
node --check frontend/script.js
```

## 7. Verification

- All 12 Python modules parsed, and all three Python 3.12 unit and integration tests passed. They cover schema validation, the MQTT callback, invalid counts, latest readings, SQLite persistence and history filters, REST, and WebSocket events.
- The loopback aMQTT smoke test passed with two simulator messages saved and retrieved over REST, and an offline status after normal shutdown. A malformed message sent through the broker incremented the invalid count without appending to history.
- JavaScript syntax and Git whitespace checks passed. A Node test with mocked DOM fields confirmed display of valid zero, SI units, and the reset to Unavailable when switching to a connectivity-only message. The original temporary sketch hash matches HEAD.
- ESP32 firmware compile passed for esp32:esp32:esp32 with the Espressif 2.0.17 core and placeholder secrets. Arduino reported 762,585 bytes of flash (58%) and 45,336 bytes of global RAM (13%). A temporary short Windows build path resolved the initial path-length failure. The retry also resolved the INA219 address constant collision with the library macro.
- Physical flashing, instrumented USB power verification, real sensor accuracy, hardware disconnect and reconnect, browser rendering, and authenticated Mosquitto or cloud operation were outside the executed test coverage.

## 8. Known limits and next development stage

The new firmware supports trusted LAN MQTT. There is no application acknowledgement, delivery guarantee, compression, reconstruction verification, or adaptive transmission in this baseline. SQLite stores each accepted reception, including possible duplicates, with its own row ID. Live state restores from subsequent MQTT messages. There is no automatic retention policy. USB input readings describe the measured branch and provide no battery state-of-charge information.

1. Record the DevKit revision and verify the I2C pin map, breakout logic voltage, shunt rating and routed loads.
2. Test the simulator against the actual Mosquitto configuration on the Windows LAN. Confirm the backend is reading the intended topic and clients each have the correct ACL.
3. Compile and upload the separate development sketch to the identified COM port. Start with INA219 disabled. Verify retained status, MPU6050 axes and units, WebSocket values and stored history.
4. Compare the INA219 branch against a reference meter at idle and under Wi-Fi activity. Enable reporting only after confirming wiring and calibration. Verify unplug, Last Will, stale timeout and reconnect behavior.
5. Capture representative baseline data before designing reversible compression and testing exact reconstruction, integrity and acknowledgements.
