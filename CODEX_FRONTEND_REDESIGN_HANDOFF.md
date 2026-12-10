# CODEX Frontend Redesign Handoff

## 1. Visual direction

The monitor now uses a restrained automotive editorial style: white canvas, warm off-white telemetry area, near-black type and a small amount of Fieldlink orange. Fine rules and square-cornered panels establish structure. The header combines a compact product mark, simple section navigation and an editorial vehicle-signal headline. The interface avoids gradients, rounded dashboard cards, shadows, excessive badges and decorative icons.

## 2. Colors and typography

- White `#FFFFFF` for the page.
- Off-white `#F8F7F3` for telemetry.
- Automotive orange `#F36B32` for active state accents and key count.
- Near-black `#171717`, charcoal and muted warm grey for type and rules.
- Green and red remain reserved for connected/online and disconnected/offline indicators.
- Manrope for display headings, DM Sans for interface text and DM Mono for telemetry metadata/code.

## 3. Illustrations

Two original inline SVG line drawings are embedded in the page: a small car following a curved road beside the masthead and a waiting car in the no-device state. Both use fine charcoal lines with restrained orange details. A short line-draw/motion reveal is used on the masthead illustration, and reduced-motion preferences are honored. No external image assets or emoji illustrations were added.

## 4. Files changed

- `frontend/index.html` — reorganized the existing monitor into editorial navigation, masthead, three independent connection indicators, device/empty-state panel, telemetry panel, activity timeline and footer. Existing status/data IDs are retained where possible; device status is now `device-panel-status`.
- `frontend/style.css` — replaced the dark rounded-card theme with the white/orange palette, squared panels, responsive grid, SVG treatment, and reduced-motion rules.
- `frontend/script.js` — retained the REST/WebSocket flow and added empty-device visibility, the new status binding, broker update helper, and activity rendering into the new timeline container. Simulated versus physical labeling is still driven by the backend `simulated` boolean.
- `CODEX_FRONTEND_REDESIGN_HANDOFF.md` — this report.

No backend, MQTT, firmware, environment or security configuration was changed.

## 5. Existing functionality preserved

- Independent website/backend, backend/MQTT, and device states.
- REST polling for `/api/health`, `/api/devices`, and `/api/messages/latest`.
- WebSocket initial snapshot and event handling for broker, telemetry, device and activity updates.
- Automatic WebSocket reconnection.
- Device ID, simulated/physical label, online/offline state, last-seen, and message count.
- MQTT topic, latest receive time, complete parsed JSON or safely rendered raw payload.
- Recent activity timeline with escaped event text.
- No-device state starts as unknown and shows no fabricated telemetry.

## 6. Verification results

| Check | Result | Evidence / limits |
|---|---|---|
| Website loads | PASS | Opened `http://localhost:8000`; page title and full layout rendered in the browser. |
| Website to backend | PASS | Browser connected to `/ws`; UI showed Connected and logged the backend connection. |
| Backend to MQTT | PASS | Browser showed Connected using the live health/snapshot event. |
| ESP32 indicator | PASS (unknown state shown correctly) | No device message was present; UI showed Unknown and “Waiting for device message.” |
| Empty state | PASS | Car-on-road illustration and no-device text visible; message count remained 0. |
| Telemetry empty state | PASS | Topic and payload area showed “No MQTT message received” and waiting copy, without invented sensor values. |
| Activity panel | PASS | WebSocket connection event rendered in the timeline. |
| Frontend JavaScript syntax | PASS | `node --check frontend/script.js`. |
| DOM binding IDs | PASS | Required binding IDs present; no duplicate IDs. |
| Mobile layout | PASS | Checked at 325 CSS px viewport; document width matched viewport (no horizontal overflow). Viewport reset afterward. |
| Browser errors/warnings | PASS | None reported by the browser console during preview. |
| Live telemetry/device event rendering | NOT TESTED in this redesign session | No device/simulator was connected to this authenticated broker during visual verification. The earlier V2 handoff records the prior simulated pipeline test; this visual update did not repeat it. |
| Live simulated label | NOT TESTED in this redesign session | The DOM binding remains `device.simulated` → SIMULATED/PHYSICAL. No current simulated-device event was sent. |
| Physical hardware | NOT TESTED | No physical ESP32 was connected; no hardware claim is made. |

The browser preview was visually inspected and left open at the local app. No screenshot file was saved. The preview displayed the live state at inspection time: website connected, broker connected, device unknown.

## 7. Remaining issues

- The live device and telemetry states need a follow-up visual check when a physical ESP32 or authorized simulator publishes through the broker.
- The supplied brief refers to an inspiration image, but no separate inspiration image was available in the attached brief; the illustrations were drawn directly as inline SVGs to match the written direction.
- The page uses Google Fonts with local sans/monospace fallbacks if offline.

## 8. Run and inspect

From `/Users/abhishekfunde/Desktop/EDI`, start the backend as documented in the project README:

```sh
.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open `http://localhost:8000`. If backend dependencies are not installed, activate `.venv` and run `python -m pip install -r requirements.txt`. The broker must be configured and running for its indicator to show Connected; the device indicator changes only after an actual MQTT device message.
