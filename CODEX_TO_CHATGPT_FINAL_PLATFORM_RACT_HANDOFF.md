# EDIII / Fieldlink — RACT platform handoff

## Repository audit

The existing checkout had substantial uncommitted firmware, backend, frontend, test and documentation work. Git status was recorded before edits. The production-development sketch emits ArduinoJson baseline v1 using float-derived SI acceleration and angular velocity, sequence, uptime, IMU identity and availability. Raw MPU register counts are absent from the payload. INA219 reports the separate 3.3 V branch when trusted. The repo's dual-listener broker uses existing accounts, topics and ACLs. FastAPI/Paho validated accepted packets, broadcast them through the existing WebSocket, and stored a reserialized JSON projection in SQLite. Exact MQTT payload bytes were previously available only transiently. Experimental telemetry v2 remains isolated. Before this work, the dashboard was a lightweight vanilla JavaScript Overview, Telemetry and Diagnostics app with no chart dependency. Local configuration was reviewed by key name only.

## Implementation

- `backend/ract/codecs.py`, `encoder.py`, and `packet.py` implement exact RAW Decimal, scaled-integer delta/ULEB128, delta RLE, exact binary64 XOR, and bounded zlib. Codecs are independently decoded before selection. Descriptor, scale and section payload bytes determine the winner. Reported full packet savings include the header, archive and all channel sections. Entropy and delta statistics explain predictability without determining selection.
- `backend/ract/service.py` adds the post-ingest SQLite inbox, bounded background block processing, per-device session inference, source timestamps, gap and duplication markers, timeout/flush finalization, persisted metrics and atomic acknowledgement. No compression or benchmark work occurs on the MQTT callback.
- `backend/config.py`, `mqtt_client.py`, `telemetry_store.py`, `device_manager.py`, `main.py`, and `.env.example` attach the worker and preserve the baseline MQTT, REST and WebSocket path. The reception timestamp used by the baseline monitor now includes milliseconds. No ESP32 firmware, broker config, ACLs or credential files were changed.
- `backend/ract/api.py` exposes summary, filtered/paginated history, block metadata, independent verification, partial flush, protocol, benchmarks and export. Existing routes remain available, including `/telemetry`. `tools/decode_ract.py` works without an app or broker. `backend/ract/benchmark.py` generates measured synthetic benchmark results and a separate read-only historical numeric study.
- `frontend/index.html`, `script.js`, and `studio*.js/css` extend the existing app into six workspaces with a persistent device filter. Overview includes an animated custom isometric RC car. Live Monitor uses the existing socket and bounded charts. Motion Analysis includes per-axis traces, magnitude, histograms, rolling stats, sample timing, jerk and an explicit threshold demonstration. RACT Lab includes process steps, archive/numeric/whole-packet comparisons, ratios, latency, per-channel entropy, codec selection heatmap, block verification and sample counts. The inspector compares exact-decimal source/decoded values, candidate sizes, scaled differences, run distributions and originals. Data Explorer filters records and exports one block. Diagnostics shows the existing connection and sensor state plus RACT storage, pending and rejection counts. Decorative illustrations and process motion respect reduced-motion settings.
- `tests/test_ract.py` and `tests/ract_browser_smoke.py` cover the engine, archive and legacy paths, storage/API, browser rendering and compatibility. README, the baseline schema notes and architecture link the new [RACT architecture](docs/ract-architecture.md), [packet specification](docs/ract-packet-spec.md), [codec reference](docs/ract-codecs.md), [reconstruction guide](docs/ract-reconstruction.md), [benchmark method](docs/ract-benchmark-methodology.md), and [insurer export guide](docs/insurer-data-integration.md).

## Reconstruction and retention

The byte-exact archive retains accepted original MQTT bytes with topic, device, receive timestamp, sequence, uptime, byte length and a big-endian length prefix per message. The numeric path parses original JSON as Decimal. It preserves reported SI values as represented on the wire, including signed zero, with exact raw or zlib fallback when transformations do not apply. It cannot recover untransmitted MPU counts. Float XOR is eligible only on exact Decimal round trips. Oversized numeric channels can be marked unavailable for structured compression while their exact source bytes remain recoverable.

The public packet is `RACT` + u32 header length + canonical JSON header + binary archive and channel sections. CRC-32 and SHA-256 cover the framed archive, canonical numeric channels and block manifest/body. The decoder checks the reconstructed channels against separately parsed archived sources. That establishes content consistency; sender authentication is outside this format.

The default block size is 32. Actual source reception intervals and optional device uptime are retained. Duplicate and late receptions stay in the archive. Missing data stays null. Because baseline v1 has no boot ID, device sessions are inferred from sequence/uptime resets, with documented ambiguity. Archived references and packet content coexist by default. `RACT_RETAIN_RAW=false` removes verified standalone source references after commit. Baseline JSON is still retained, so representation savings are not a disk-usage result. Earlier telemetry rows lack wire bytes and are not backfilled as exact archives.

## Data access

- `GET /api/ract/summary` aggregates packet and component sizes, counts and channel metrics.
- `GET /api/ract/blocks` supports device, session, date, codec, verification, savings and cursor filters.
- `GET /api/ract/blocks/{block_id}` and `/verify` expose metadata and independently check the stored packet.
- `GET /api/ract/blocks/{block_id}/export?format=...` supports CSV, exact-decimal JSON, JSONL with Base64 originals, binary MQTT frames, RACT packet and metadata.
- `POST /api/ract/flush` requests partial finalization. `GET /api/ract/protocol` and `/benchmarks` provide reference artifacts.

The local workflow keeps the dashboard on loopback. Hand exports to external consumers as files or through an access-controlled delivery layer. The public decoder and specification do not require ESP32 firmware or private server state.

## Verification and measured results

All 12 Python tests passed. Coverage includes established telemetry schemas, legacy simulator compatibility, malformed messages, INA219 null/zero behavior, exact Decimal and raw-byte round trips, signed limits, varint and RLE handling, RAW selection including descriptor cost, bounded decompression, corruption/truncation and invalid codec metadata, source ordering, durable timeout recovery, REST exports, SQLite and WebSocket delivery. All frontend files passed JavaScript syntax checks. The standalone decoder verified the checked-in synthetic packet.

An isolated Uvicorn instance with a unique MQTT client ID and temporary database subscribed to the already running Windows broker. The real simulator published there. Chromium verified the Lab displayed an actual verified block, showed the simulated device and unavailable motion, and could reveal archived original MQTT. Browser checks also covered 390 px layout, reduced motion, and live chart updates and pause using explicitly simulated browser fixtures. No new physical ESP32 frames arrived during that isolated check. Physical upload and calibration were outside this phase.

| Dataset | Raw packet B | Encoded packet B | Savings |
| --- | ---: | ---: | ---: |
| Synthetic stationary | 22,184 | 9,329 | 57.95% |
| Synthetic smooth | 22,848 | 9,758 | 57.29% |
| Synthetic high variation | 23,572 | 10,615 | 54.97% |
| Synthetic repeated | 22,134 | 9,345 | 57.78% |
| Synthetic random | 23,869 | 10,728 | 55.05% |
| Synthetic large-random numeric stress | 28,107 | 12,988 | 53.79% |
| Synthetic partial | 4,840 | 3,094 | 36.07% |
| Synthetic missing samples | 23,260 | 10,583 | 54.50% |

Each synthetic dataset was run seven times and verified. Timing medians and min/max, metadata sizes, archive/numeric metrics and per-channel codec choices are in [benchmark results](docs/ract-benchmark-results.json). JSON framing is compressible even when numeric data varies widely. These are complete packet savings after MQTT ingestion.

A separate seven-run read-only study used seven contiguous historical physical ESP32 motion frames already stored locally. The structured representation, including channel descriptors, measured **772 → 441 bytes (42.9% smaller)**, using delta on all six channels. The exactness check applies to the stored numeric projection. Original MQTT bytes and original numeric spelling are unavailable for those older records. [Historical numeric results](docs/ract-historical-results.json)

## Run and demonstrate on Windows

From the repo root, keep the existing Windows Mosquitto service running. Start the project broker and updated backend in separate PowerShell windows if they are stopped. If an older Uvicorn instance is running, restart that project backend so it loads the new code.

```powershell
& 'C:\Program Files\Mosquitto\mosquitto.exe' -c broker/mosquitto.conf -v
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
.\.venv\Scripts\python.exe tools/mqtt_simulator.py --interval 1 --count 6
```

Open http://127.0.0.1:8000. For a short capture, use **Finalize partial blocks** in the Lab or Explorer. Select a block and channel, compare its RAW and encoded bytes and exact values, then download a packet. Open Live Monitor or Motion Analysis while the physical ESP32 publishes to show live motion. The simulator intentionally sends null sensor fields. Use the synthetic benchmark for codec behavior across signal classes and independently decode the packet below.

- [RACT Lab screenshot, verified simulator capture](docs/ract-vectors/ract-lab.png)
- [Synthetic example packet](docs/ract-vectors/synthetic-partial.ract) and [expected decoded output](docs/ract-vectors/synthetic-partial-decoded.json)

## Limits and remaining validation

This is post-ingest compression. There is no measured reduction of original uplink bytes, Wi-Fi airtime or ESP32 energy. There is no sender authentication in the RACT packet. Packet counts are arrival frames, and only complete motion frames contribute six usable values. The live browser shows local measurements and demonstration thresholds, with no validated driving classifier. The wire format does not carry a boot ID, and stale frames around a restart may be ambiguous. The browser's plots use JavaScript numbers for display; insurer exports preserve exact decimal strings. The configured local service is single-worker. The next useful validation is a fresh physical capture and a device restart while the updated backend is running, followed by its archive and reconstructed export check. No commit or push was made.
