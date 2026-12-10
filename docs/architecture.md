# Phase 0 audit and architecture baseline

## Audit (2026-12-10)

- Working application: FastAPI (`backend/main.py`), Paho MQTT (`backend/mqtt_client.py`), in-memory device state and WebSocket fan-out, vanilla HTML/CSS/JS monitor.
- Local Mosquitto is configured for authenticated LAN MQTT on the Mac's private interface. FastAPI is loopback-only. Cloud TLS settings remain available.
- `firmware_test/esp32_mqtt_test.ino` is a temporary connectivity sketch; the earlier handoff records successful classic ESP32 compilation. It is not production sensor firmware.
- No production ESP32 firmware, circuit diagram, schematic, sensor wiring, calibration data, or physical hardware measurements are present in this workspace. Current MQTT device account is configured for `ESP32-001`; no claim of physical connectivity is supported.
- No INA219 placement, battery divider, boost topology, LiPo capacity, or ADC calibration evidence is present. GPIO21/22 and 34 are therefore assumptions from the project brief, not verified wiring.
- Existing frontend has been visually redesigned and existing connectivity endpoints remain intact. MQTT topics currently use `devices/{device_id}/telemetry` and `/status`; no versioned adaptive telemetry contract or command/ack topic exists yet.

## Preserve

Keep FastAPI/Paho, local Mosquitto authentication/ACLs, the current `/api/*` and `/ws` interfaces, and the temporary connectivity sketch. Add production sensor firmware in a separate tree only after obtaining the actual circuit and board. Keep the website on loopback and never expose broker credentials to JavaScript.

## Conflicts and assumptions to resolve

The task's tier voltage cutoffs, CPU clocks, sample/publish rates, jerk limits, deadband, event thresholds, battery capacity, INA219 measurement side, and risk/fidelity tolerances are proposals—not calibrated operating values. Battery voltage alone is not a reliable state-of-charge estimate without cell chemistry, load, calibration, and hysteresis. INA219 power is rail-specific and cannot be called battery power unless installed and calibrated at the battery input. Gravity removal requires sensor calibration/orientation assumptions. “Kinesthetic entropy” needs an explicit statistical definition before implementation. AES-GCM must not be added without a persistent unique nonce/sequence strategy and key provisioning design.

## Controlled implementation order

1. Obtain schematic, bill of materials, exact ESP32 variant, sensor placement, voltage-divider values, battery chemistry/capacity, and existing source firmware.
2. Freeze a versioned telemetry envelope and deterministic quantization codecs with host-side tests.
3. Implement sensor-independent firmware modules and a simulator; then sensor drivers after pin/power review.
4. Add SQLite, validation/reconstruction and command/ack handling to the existing FastAPI app.
5. Build four dashboard panels from provenance-labelled stored data.
6. Bench-test sensors and energy/fidelity trade-offs before making performance claims.
