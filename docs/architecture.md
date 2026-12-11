# EDIII / Fieldlink architecture

## Current prototype

The USB power bank supplies the ESP32 DevKit. The MPU6050/MPU6500 breakout provides motion sensing, and the INA219 samples the 3.3 V motion sensor supply branch. Its numeric branch telemetry is gated on shunt and reference-meter verification. USB input telemetry remains unavailable for this wiring. See the [hardware baseline](../EDIII_HARDWARE_BASELINE_V2.md) for the wiring diagram, pin map, BOM, and bench checks.

The regulated USB output carries no internal cell voltage or state-of-charge information. The prototype has no LiPo voltage tier cutoffs. Motion complexity, jerk, RSSI, and verified power measurements remain candidate adaptive-control inputs. The measured sensor branch covers only its connected load. Battery-aware operation is reserved for future production hardware with a verified battery measurement path.

## Software and integration

The [RACT engine](ract-architecture.md) consumes a durable post-ingest inbox, independently reconstructs source bytes and represented numeric values, and records verification and representation sizes.

- The temporary ESP32 sketch publishes connectivity telemetry and status to MQTT. The earlier handoff records a successful classic ESP32 build. Physical sensor and power measurements remain unverified.
- FastAPI and Paho subscribe to `devices/{device_id}/telemetry` and `devices/{device_id}/status`. FastAPI serves the dashboard, REST endpoints, and WebSocket updates. The [Windows Mosquitto configuration](../broker/README.md) uses authenticated MQTT on loopback and the Wi-Fi address, with separate backend, simulator and physical device topic permissions.
- The [telemetry v2 contract](telemetry-contract-v2.md) describes USB input measurements. The live MQTT path validates [baseline v1](telemetry-baseline-v1.md), stores accepted messages in SQLite, and broadcasts them through WebSocket. The experimental v2 decoder remains isolated.
- The separate development firmware target implements sensor acquisition. Verify the actual branch shunt and reference-meter readings before enabling trusted INA219 telemetry. Validate measured data and its provenance through MQTT and the dashboard before tuning any adaptive policy.
