# CODEX → CHATGPT PROJECT HANDOFF REPORT V4

## A. Summary and audit

Inspected the workspace. Existing FastAPI/Paho/local Mosquitto/website and temporary ESP32 MQTT sketch are present. There is no production firmware, schematic, circuit diagram, sensor calibration, or physical board evidence in the workspace. See [docs/architecture.md](docs/architecture.md).

## B–C. Architecture

Preserved the existing FastAPI application and MQTT topics. Added an architecture audit and a proposed JSON telemetry v2 contract. No decoder, SQLite store, sensor firmware, adaptive policy, crypto envelope, or dashboard diagnostics were implemented in this turn. The proposed contract is not deployed.

## D. Files created

- `docs/architecture.md` — audit, assumptions, risks and staged implementation order.
- `docs/telemetry-contract-v2.md` — draft versioned telemetry contract and provenance rules.
- `CODEX_TO_CHATGPT_HANDOFF_V4.md` — this report.

No existing app, broker, credential, or firmware files were modified.

## E–G. Hardware/firmware

Actual sensor features: NOT TESTED; no production firmware or hardware available. Temporary connectivity sketch: preserved. Firmware compilation: PASS in prior V3 report for classic ESP32; no compilation was rerun in this audit. Physical hardware test: NOT TESTED.

## H. MQTT/backend

Existing MQTT/backend implementation is preserved. New telemetry v2 decode, sequence/replay validation, SQLite logging, downlink policy, and device ACK: NOT TESTED / not implemented. No test MQTT messages were sent in this task.

## I–M. Protocol, quantization, security, measurement, efficiency

- Versioned JSON envelope: draft only; not wired to ingestion.
- Quantization codecs and round-trip tests: NOT TESTED / not implemented.
- AES-GCM: NOT TESTED / not implemented in this phase. No packet format or nonce/key lifecycle was invented.
- INA219 placement and battery measurement: NOT TESTED; circuit unknown.
- Energy savings, bytes saved, fidelity, runtime and Pareto results: NOT TESTED; no measurements exist.
- Dashboard redesign: existing connectivity-focused frontend preserved; the requested four diagnostic panels were not built.
- Downlink command/ack: NOT TESTED / not implemented.

## N. Screenshots

No new screenshot captured. Existing browser preview is documented in `CODEX_FRONTEND_REDESIGN_HANDOFF.md`.

## O–P. Remaining problems

The hardware topology, ESP32 model, sensor connections, INA219 measurement side, ADC divider, battery chemistry/capacity, production firmware, calibration procedure, risk thresholds, cryptographic key provisioning, and acceptable fidelity/energy targets are unknown. Proposed values in the master brief must be treated as experimental starting points, not validated settings.

## Q. Missing hardware/configuration

Physical ESP32 and sensors, circuit/schematic, wiring/pin map, battery specifications, production firmware source, calibrated reference data, and any cloud deployment credentials are unavailable here.

## R. Existing run commands

From `/Users/abhishekfunde/Desktop/EDI`:

```sh
/opt/homebrew/opt/mosquitto/sbin/mosquitto -c broker/mosquitto.conf -v
.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open `http://localhost:8000`. These commands run the existing connectivity monitor; they do not enable the proposed v2 contract.

## S–T. Exact next milestone/context

Next: provide the actual schematic/pin map, exact ESP32 board, sensor and INA219 placement, battery/divider specifications, and any production firmware. Then implement and test the versioned encode/decode and quantization library before integrating sensors or changing the backend. Preserve provenance labels and do not report physical, energy, or fidelity results until measured.
