# Fieldlink INA219 demonstration handoff

## Panel

Live Monitor contains an **INA219 sensor branch** panel with bus voltage in V, shunt voltage in mV, branch current in mA, and branch power in mW. The history chart can display any of the four metrics. The diagram shows the ESP32 3.3 V rail, INA219 VIN+, INA219 VIN−, and the MPU6500 plus potentiometer branch. It also identifies the direct 3.3 V supply to INA219 VCC.

**Physical telemetry** is the default on each visit. The panel reads the existing `sensor_branch_3v3` object only from non-simulated baseline messages with both `available` and `trusted` set. Missing measurements remain unavailable and valid zero remains valid. The history holds up to 60 observations from the current device during the page visit and resets when the source changes. Branch power is converted from W to mW for display.

**Demonstration** generates an independent history in browser memory. It varies current and supply voltage gently, calculates shunt drop using a nominal 0.1 Ω shunt, and calculates power as load-side bus voltage times branch current. The panel displays **Demonstration data · browser only** throughout demo mode. Selecting a mode affects just this panel.

## Modified files

| File | Change |
| --- | --- |
| [frontend/script.js](frontend/script.js) | Passes the message already being rendered by Live Monitor to the panel. Existing motion, payload, USB and device status rendering remain on their existing paths. |
| [frontend/studio.js](frontend/studio.js) | Mounts the panel on Live Monitor, reuses the SVG chart renderer and keeps physical and demonstration histories separate. |
| [frontend/studio.css](frontend/studio.css) | Adds scoped styles for the branch measurements, source label and responsive topology diagram. |
| `CODEX_TO_CHATGPT_FIELDLINK_INA219_DEMO_HANDOFF.md` | This handoff. |

## Verification

- Chromium verified the panel at 1440 px and 390 px, including the persistent demo label, changing values, consistent voltage/current/power, mode switching and mobile fit with reduced motion.
- The current physical ESP32-001 sent additional MPU6500 messages while the demo ran. Live Monitor continued displaying physical motion, and Motion Analysis rendered its physical motion chart.
- Browser-only fixtures verified trusted branch values, zero, conversion from watts to milliwatts, rejection of untrusted and simulated branch readings, and clearing history when the source changes. Hardware INA219 calibration was outside this frontend verification.
- Chromium recorded zero outgoing WebSocket frames, zero HTTP write requests and no uncaught JavaScript exceptions in the test. The generator has no network or persistent storage calls. Its samples stay in the panel and never pass through the application telemetry handler.
- SHA-256 hashes matched before and after for all 24 inventoried files across `backend/`, `firmware/`, `firmware_test/` and the local environment configuration. The browser used the existing server and performed read-only application traffic. The implementation and checks made no SQLite edits, MQTT publishes or RACT mutations.
- All five frontend JavaScript files passed `node --check`.

All changes remain in the working tree.
