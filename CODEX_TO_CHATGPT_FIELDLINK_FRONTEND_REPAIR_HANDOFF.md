# Fieldlink frontend repair handoff

## Root cause

The Uvicorn process serving port 8000 had loaded an older version of the application. Its OpenAPI route table exposed `/`, `/telemetry` and `/diagnostics` but lacked the four affected routes. The current checkout already defined each missing route. Before editing, Chromium opened all four URLs on port 8000 and recorded a document-level 404, an empty title, and the body `{"detail":"Not Found"}`. The browser never received the dashboard HTML at those URLs.

| Affected workspace | Failing route | Confirmed effect before repair |
| --- | --- | --- |
| Live Monitor | `/live` | HTTP 404. The older process exposed the legacy `/telemetry` URL only. The live payload and motion panels could not mount. |
| Motion Analysis | `/motion` | HTTP 404. The missing document prevented the motion controls and charts from mounting. |
| RACT Lab | `/ract` | HTTP 404. The older route table also lacked the RACT data endpoints. The summary, benchmark and inspection panels could not mount. |
| Data Explorer | `/explorer` | HTTP 404. The missing document prevented the filter, block detail and export interface from mounting. |

A clean instance of this checkout passed the original Chromium smoke test before the edits. I restarted the verified port 8000 Uvicorn process with the current checkout and its usual configuration. The landing page and all six workspace URLs returned HTTP 200 after the restart.

## Frontend repairs and architectural findings

- Each workspace link loads a separate document from a FastAPI route. A running Uvicorn process without reload can serve changed static assets alongside an older in-memory route table. A restart loads route changes already on disk. I also checked the JavaScript load order, DOM targets, styles, chart construction, API paths and WebSocket startup. The current workspace HTML loads four classic scripts in dependency order and uses native SVG charts.
- Fieldlink now renders the workspace shell and panels independently of REST and WebSocket availability. Device, health, latest payload and history requests report their own failures. Polling and WebSocket retry resume after a browser history restore. The dashboard uses one WebSocket and one device selector listener per document.
- Motion charts use mounted containers, skip missing measurements, keep a real zero, and preserve the simulator label. A chart failure reports the affected plot and logs the exception while sibling charts and controls remain available. A history request merges readings that arrived during the request and drops responses for an older device selection.
- RACT summary, benchmarks, block listing, decoded channels and original MQTT frames have their own loading, empty and error states. Changing filters invalidates the previous block detail. Data Explorer reloads the list on a cached browser return. The existing block verification, archive viewer, filter controls and six download links are retained.
- The repair used the existing workspace layout and landing artwork. The restart loaded the existing backend application with its configured telemetry database and broker. Test runs used a separate SQLite database, local broker and browser profile.

## Exact files changed

| File | Change |
| --- | --- |
| [frontend/index.html](frontend/index.html) | Workspace status region, JavaScript-required message and favicon using the existing signal artwork. |
| [frontend/script.js](frontend/script.js) | Independent REST requests, status and history handling, device selection updates, WebSocket retry and browser history lifecycle. |
| [frontend/studio.js](frontend/studio.js) | Optional local storage, device selector synchronization, panel mounting guard and chart-level error handling. |
| [frontend/studio-motion.js](frontend/studio-motion.js) | Loading and empty motion states, nullable readings, in-flight history merging and chart isolation. |
| [frontend/studio-ract.js](frontend/studio-ract.js) | Panel-scoped status, safe optional metrics, filter and inspection freshness, and browser history refresh. |
| [frontend/studio.css](frontend/studio.css) | Workspace and component status styling using the existing Fieldlink colors. |
| `CODEX_TO_CHATGPT_FIELDLINK_FRONTEND_REPAIR_HANDOFF.md` | This handoff. |
| `docs/frontend-repair/` | Eight Chromium screenshots listed below. |

## Workspace browser checks

Each row passed at a 1440 px desktop viewport and a 390 px mobile viewport. Chromium opened each workspace from navigation and directly, checked its visible main content, observed its loading and empty states, then navigated away and returned. On return it checked for one active navigation selection, one open WebSocket, one device selector change handler, unique workspace IDs and at most one SVG per chart container. Direct `/?workspace=overview` and the legacy `/telemetry` URL were also exercised.

| Workspace | Result and observed content |
| --- | --- |
| Overview | Pass. Device and payload cards, connection status, motion loading and empty RACT summary. |
| Live Monitor | Pass. Payload, device context and motion chart. The real MQTT simulator displayed as simulated. Null sensor readings showed as unavailable. |
| Motion Analysis | Pass. Time-series controls, distribution, rolling mean and variance, jerk and motion events. A browser-only numeric fixture exercised SVG output and pause/resume. An injected SVG failure affected a single plot and the plot recovered on redraw. |
| RACT Lab | Pass. Verification summary, block comparison, synthetic benchmarks, verified block details, original MQTT view and export links. |
| Data Explorer | Pass. Block filters, filtered empty result, verified detail, original MQTT and export links. Returning through browser history revealed blocks ingested while the page was away. Simulated browser cache restore events also refreshed the existing document twice, with one active WebSocket and one device selector listener per return. |
| Diagnostics | Pass. Connection chain, activity area, and telemetry history loading and empty states. |

## Failure scenarios and console

- **Empty database and MQTT disconnected.** All six rendered against a new SQLite database with the configured test broker offline. The status rail showed MQTT disconnected with the WebSocket connected. Reduced-motion emulation disabled the workspace decorations at 390 px.
- **Data service unavailable.** All six rendered with the document available, API responses forced to HTTP 503, and the WebSocket forced unavailable. A separate test forced only the telemetry history API to fail. An isolated broker shutdown and a subsequent backend shutdown left the open Motion Analysis page visible and updated connection status.
- **Simulator and unavailable sensor values.** The real local MQTT simulator published four samples. The isolated backend archived and verified them. No physical ESP32 frames were observed in the isolated test. The temporary numeric fixture stayed in the browser and was labeled simulated.
- **Browser console.** During normal runs, Chromium recorded no uncaught JavaScript exceptions, Fieldlink console errors or failed Fieldlink resources across the six workspaces. Induced API, socket and chart failures produced the expected diagnostics. The normal-run assertion excluded the external Google Fonts stylesheet.
- **Existing Python suite.** `python -m unittest discover -s tests -v` passed all 12 tests with a temporary SQLite path.
- **JavaScript syntax.** `node --check` passed for `landing.js`, `script.js`, `studio.js`, `studio-motion.js` and `studio-ract.js`.
- **Existing Chromium smoke.** `tests/ract_browser_smoke.py --isolated --landing-screenshots <temporary directory>` passed the RACT and landing checks, including real simulator WebSocket transitions, six routes, and landing artwork. The expanded Chromium matrix ran separately using Chrome DevTools Protocol.

## Screenshots

These captures use the isolated MQTT simulator's stored data. The simulator intentionally leaves physical sensor values unavailable.

| Workspace | 1440 px desktop | 390 px mobile |
| --- | --- | --- |
| Live Monitor | [Desktop](docs/frontend-repair/live-1440.png) | [Mobile](docs/frontend-repair/live-390.png) |
| Motion Analysis | [Desktop](docs/frontend-repair/motion-1440.png) | [Mobile](docs/frontend-repair/motion-390.png) |
| RACT Lab | [Desktop](docs/frontend-repair/ract-1440.png) | [Mobile](docs/frontend-repair/ract-390.png) |
| Data Explorer | [Desktop](docs/frontend-repair/explorer-1440.png) | [Mobile](docs/frontend-repair/explorer-390.png) |

## Remaining limitations

- The workspace document and static files are served by the same FastAPI process. An open workspace can stay visible and report a service outage. Opening a new tab while that process is fully stopped requires the server to return before it can deliver the page.
- Physical ESP32 telemetry was outside the observed test data. Browser coverage used Chromium and the two requested viewport sizes. Chromium reloaded the document on Back in this run. The same-document cache restore handler was exercised separately with simulated browser lifecycle events.
- The repaired localhost instance is running on port 8000. All changes remain in the working tree. No commit or push was made.
