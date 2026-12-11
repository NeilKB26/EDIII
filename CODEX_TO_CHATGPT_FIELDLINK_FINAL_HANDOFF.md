# Fieldlink final website handoff

## Canonical website

The redesigned Fieldlink website is canonical. The default URL `/` serves `frontend/landing.html`, with the orange SUV, road scene and animation, doodles, Instrument Sans and DM Mono typography, and the existing responsive layout and interactions. **Open dashboard** enters Overview. The dashboard uses the repaired shared workspace shell for all six pages.

I compared the redesign and repair handoffs with the templates, styles, JavaScript and route definitions in the checkout. The older dashboard-only entry is represented in Git history. The current checkout already runs the redesigned landing and the repaired workspaces together in a single frontend tree. All required repaired features were present, so the consolidation reused the existing integration. [Visual redesign handoff](CODEX_TO_CHATGPT_FIELDLINK_VISUAL_REDESIGN_HANDOFF.md) · [Frontend repair handoff](CODEX_TO_CHATGPT_FIELDLINK_FRONTEND_REPAIR_HANDOFF.md)

## Files reused and documentation updated

| Area | Files and behavior |
| --- | --- |
| Redesigned landing | `frontend/landing.html`, `frontend/landing.css`, `frontend/landing.js` and `frontend/landing-art/` supply the visual design, responsive breakpoints, animation, live preview and benchmark evidence. |
| Workspace shell | `frontend/index.html` and `frontend/style.css` supply navigation, the status rail, device selector and workspace layout. |
| Repaired monitoring and charts | `frontend/script.js`, `frontend/studio.js`, `frontend/studio-motion.js` and `frontend/studio.css` supply REST snapshots and history, WebSocket reconnect, selection and status, SVG charts, null readings and scoped loading, empty and error states. |
| Repaired RACT and Explorer | `frontend/studio-ract.js` supplies block and benchmark views, filters, verification and decoded channels, the original MQTT archive viewer and export links. |
| Existing route wiring | `backend/main.py` already serves the redesigned landing at `/` and the shared dashboard at the six workspace URLs. `/?workspace=overview` and `/telemetry` also work. |
| Documentation | `README.md` identifies the canonical landing and dashboard entry points. This handoff records the comparison and verification. |

The consolidation changes are documentation only and remain in the working tree.

## Browser smoke results

Chromium opened the redesigned landing page and all six workspaces at 1440 px desktop and 390 px mobile. The tests verified navigation, direct URLs, visible main content, usable layouts, loading and empty states, and navigation away and back. The landing smoke also checked the orange SUV and doodles, desktop hero animation, reduced motion and the live preview.

| Workspace | Verified behavior |
| --- | --- |
| Overview (`/overview`) | Device and payload panels, connection status, motion panel and RACT summary. |
| Live Monitor (`/live`) | Received messages from the actual MQTT simulator while the page was open. The simulator was labeled correctly and null readings showed as unavailable. |
| Motion Analysis (`/motion`) | Rendered numeric SVG plots from a clearly labeled browser-only fixture. Pause and resume worked. An injected chart failure left the other charts visible and the affected plot recovered on redraw. |
| RACT Lab (`/ract`) | Displayed simulator blocks, size comparison, verification, decoded channels, synthetic benchmarks and original MQTT frames. |
| Data Explorer (`/explorer`) | Filtered blocks, cleared stale inspection when filters changed, opened a verified block and viewed the original MQTT. Chromium downloaded and parsed a CSV from the UI. All six export endpoints responded. |
| Diagnostics (`/diagnostics`) | Displayed WebSocket, MQTT and device status, the simulated device identity, and telemetry history. |

- An empty SQLite database and configured but disconnected test broker left all six workspace layouts visible. Injected HTTP 503 and WebSocket failures also left the workspaces visible, with error messages. Actual broker and backend shutdowns left the open Motion Analysis page visible. On a separate isolated run, the redesigned landing showed the empty device state at both widths and stayed visible with a disconnected status after the backend stopped.
- Chromium reported no uncaught JavaScript errors across the workspace smoke. The normal workspace runs showed no Fieldlink application errors. Injected failures produced their expected diagnostics.
- The existing RACT and landing browser smoke passed on a separate isolated stack.
- The existing Python suite passed all 12 tests. `node --check` passed for all five frontend JavaScript files.
- The running localhost instance was also checked at the root landing URL, every workspace URL and the legacy Live Monitor URL.

## Remaining limitations

Browser coverage used Chromium. MQTT tests used the real software simulator and a temporary SQLite database. Hardware sensor readings were outside the observed data, so numeric motion charts used a browser-only fixture. A complete FastAPI shutdown leaves already-open workspaces visible, while a fresh navigation needs the server to deliver the page. Landing typography falls back to system fonts if Google Fonts is unreachable.
