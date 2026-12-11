# Fieldlink visual redesign handoff

## Routes and scope

- [Landing page](http://127.0.0.1:8000/) is the new Fieldlink brand experience on an updated backend. [Static preview](http://127.0.0.1:8000/static/landing.html) also works when an older backend is still running.
- [Dashboard](http://127.0.0.1:8000/?workspace=overview) opens the application Overview. The updated server also exposes `/overview`. Live Monitor, Motion Analysis, RACT Lab, Data Explorer and Diagnostics remain in the application navigation. The legacy `/telemetry` route and device selector remain.
- The only Python application change was route/template selection. Telemetry and RACT endpoints, SQLite, MQTT, WebSocket implementation and ESP32 firmware were preserved. No commit or push was made.

## Layout and data

The asymmetric hero pairs the two-part headline with a custom orange SUV and winding road. The four illustrated captions lead into The Motion Layer and a live preview. A charcoal section then explains RACT encoding, reconstruction and verification, followed by measured benchmark evidence, insurer data independence, and the dashboard entry.

The preview uses the existing `/api/devices` snapshot and `/ws` events. It prefers an online physical device, clearly labels simulated data, shows offline or disconnected state, and displays unavailable axes separately from valid numeric zero. Synthetic benchmark rows come from `/api/ract/benchmarks`. The separate historical physical result is a static copy of the measured numeric-projection artifact, with no claim of wire-byte reconstruction or live measurements. Landing-page results describe server-side representations after ingest.

## Art and motion

- `frontend/landing-art/fieldlink-suv.webp` is a custom transparent 3D-style orange SUV illustration generated with the built-in ImageGen tool, resized and encoded as WebP (960 × 640, about 124 KB). Its original generated PNG remains in the ImageGen output folder.
- `frontend/landing-art/road.svg` is a hand-authored layered road scene with contours, vegetation, traffic cones, markings and sampled-signal annotations.
- `imu.svg` depicts a layered sensor PCB, traces and XYZ axes. `signal.svg` depicts a drawn waveform with moving sample dots. `packets.svg` depicts an encoder, a smaller packet and a restored checked block. `fleet.svg` depicts an isometric connected-vehicle network. These are independent compositions.
- `frontend/landing.css` and `landing.js` implement responsive editorial layouts, subtle CSS keyframes, pointer parallax batched with requestAnimationFrame, and scroll entrances with IntersectionObserver. The hero animation stops outside its viewport, mobile suppresses the vehicle loop, and prefers-reduced-motion disables animation and scroll entrances. The graphics illustrate the system and do not represent live vehicle motion.
- `frontend/landing.html`, `backend/main.py`, `frontend/index.html` and `README.md` provide the page and route handoff. The regression changes are in `tests/test_ract.py`, `tests/ract_browser_smoke.py`, `tests/windows_mqtt_smoke.py` and `tests/landing_browser_checks.py`.

**ImageGen prompt:** Use case: stylized-concept. Asset type: hero cutout for Fieldlink, an automotive telemetry site. An original, unbranded safety-orange compact off-road SUV with tactile clay-toy proportions, chunky detailed black tires and near-black trim, clear warm grey windows, defined panel seams, roof rack, precise front lights. Camera slightly elevated, close front three-quarter view with the front facing lower LEFT and timber-warm studio light from upper left. Orange #F06427 saturated enamel with warm specular highlights and slightly stylized material. Both side wheels fully visible, clean silhouette, full vehicle with small clear margins. High-end 3D product rendering with just a hint of playful miniature character. Isolated on fully transparent background, no ground plane or scene, minimal to no detached shadow, no writing, no logos, no badges, no watermark. Horizontal composition.

## Screenshots

- [Desktop, 1440 px](docs/visual-redesign/fieldlink-home-desktop.png)
- [Mobile, 390 px](docs/visual-redesign/fieldlink-home-mobile.png)

Both captures show the real simulator’s clearly labelled offline state after a browser smoke run, with genuine benchmark artifacts and unavailable motion readings. Animation is frozen for capture.

## Verification and limitations

- All 12 Python unit and integration tests passed. All frontend JavaScript passed Node syntax checks. Git whitespace checks passed.
- The existing Windows Mosquitto smoke test passed with temporary listeners, including authenticated ACLs, simulator WebSocket updates, offline status, and backend reconnect. The existing in-process MQTT simulator smoke passed with its temporary broker.
- The isolated Chromium RACT and landing checks passed. They covered rendered artwork, the real simulator’s live/offline WebSocket transitions, a browser-only physical-label and zero-vs-unavailable fixture, benchmark labels, all six workspace routes and device selectors, desktop/mobile fit, and reduced motion. No fixture was published under a physical MQTT identity.
- Physical label handling was checked using a fixture. No fresh physical ESP32 telemetry was required or observed in the isolated browser test. The SUV and miniature scenes are illustration assets rather than a live 3D vehicle model. Typography falls back to system fonts if Google Fonts cannot be loaded.
- The existing port 8000 backend was left running. Restart that Uvicorn process when ready to load the new root route. The static preview and compatibility dashboard link are available before the restart. The broker and its running Windows service were not interrupted.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
.\.venv\Scripts\python.exe tests/windows_mqtt_smoke.py --isolated
.\.venv\Scripts\python.exe tests/ract_browser_smoke.py --isolated --landing-screenshots docs/visual-redesign
```
