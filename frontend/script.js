const $ = id => document.getElementById(id);
const activity = [];
let latestMessage = null;
let latestDevice = null;
let totalMessages = 0;
const route = location.pathname.replace(/\/$/, '') || '/';
const page = route === '/telemetry' ? 'telemetry' : route === '/diagnostics' ? 'diagnostics' : 'overview';
const pageInfo = {
  overview: ['OVERVIEW', 'Vehicle, in context.', 'A live view of the hardware, its connection and the data it sends.'],
  telemetry: ['TELEMETRY', 'Signals, as received.', 'Inspect the latest message delivered by the device through MQTT.'],
  diagnostics: ['DIAGNOSTICS', 'Every link, accounted for.', 'Connection health, device identity and the recent event trail.']
};
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

function shell() {
  const [crumb, title, desc] = pageInfo[page];
  $('crumb').textContent = crumb;
  $('page-title').textContent = title;
  $('page-desc').textContent = desc;
  document.title = `FIELDLINK — ${crumb[0] + crumb.slice(1).toLowerCase()}`;
  document.querySelector(`[data-page="${page}"]`)?.classList.add('active');
  document.querySelector(`[data-page="${page}"]`)?.setAttribute('aria-current', 'page');
  const signal = `<div class="signal-art" aria-label="Signal trace illustration"><div class="signal-label">MOTION / SIGNAL PATH <span>01—03</span></div><svg viewBox="0 0 720 190" role="img" aria-label="Abstract telemetry signal trace"><path class="gridline" d="M0 40H720M0 95H720M0 150H720M90 0V190M270 0V190M450 0V190M630 0V190"/><path class="trace pale" d="M0 107h90l25-1 15-15 20 30 22-70 25 112 22-61 24 5h82l18-1 15-15 20 27 22-49 22 73 20-37 18 2h111"/><path class="trace" d="M0 107h90l25-1 15-15 20 30 22-70 25 112 22-61 24 5h82l18-1 15-15 20 27 22-49 22 73 20-37 18 2h111"/><circle cx="480" cy="107" r="4"/></svg><div class="signal-foot"><span>DEVICE LINK / LIVE</span><span>TRACE IS DECORATIVE · DATA SHOWN BELOW IS LIVE</span></div></div>`;
  const deviceBlock = `<section class="card device-card"><div class="card-head"><div><p class="eyebrow">DEVICE / IDENTIFICATION</p><h2 id="device-id">No device discovered</h2></div><div class="device-tags"><span id="device-kind" class="tag" hidden></span><span id="device-panel-status" class="tag" hidden></span></div></div><div id="empty-device" class="empty-state"><span class="empty-index">01</span><div><h3>Awaiting a device check-in</h3><p>When an ESP32 publishes status or telemetry, its identity and connection details appear here.</p></div></div><div class="metrics"><div><span class="eyebrow">LAST SEEN</span><strong id="last-seen">—</strong></div><div><span class="eyebrow">MESSAGES RECEIVED</span><strong class="metric-count" id="message-count">0</strong></div><div><span class="eyebrow">LATEST MESSAGE</span><strong id="latest-at">Awaiting telemetry</strong></div></div></section>`;
  const payloadBlock = `<section class="card payload-card"><div class="card-head"><div><p class="eyebrow">MQTT / PAYLOAD</p><h2>Latest message</h2></div><span class="live-label"><i></i> LIVE FEED</span></div><div class="payload-meta"><div><span class="eyebrow">TOPIC</span><strong id="payload-topic">No MQTT message received</strong></div><div><span class="eyebrow">RECEIVED AT</span><strong id="payload-time">—</strong></div></div><pre id="payload">Waiting for the first message…</pre><div class="card-foot"><span>PAYLOAD PRESENTED AS RECEIVED</span><span>JSON / RAW</span></div></section>`;
  const activityBlock = `<section class="card activity-card"><div class="card-head"><div><p class="eyebrow">EVENT LOG</p><h2>Recent activity</h2></div><span class="event-count" id="activity-count">0 EVENTS</span></div><div id="activity-list" class="activity-list"><div class="empty-log">System and device events will appear here.</div></div></section>`;
  if (page === 'overview') $('view').innerHTML = `<div class="overview-grid"><div class="overview-main">${signal}${deviceBlock}${payloadBlock}</div><aside class="overview-aside"><div class="aside-heading"><p class="eyebrow">CURRENT SESSION</p><h2>From sensor<br>to screen.</h2><p>Three connected layers carry each device reading into this monitor.</p></div><div class="flow-step"><span>01</span><div><b>ESP32</b><small>Physical device</small></div><i id="flow-device" class="flow-state">WAITING</i></div><div class="flow-step"><span>02</span><div><b>MQTT</b><small>Message broker</small></div><i id="flow-mqtt" class="flow-state">CHECKING</i></div><div class="flow-step"><span>03</span><div><b>Dashboard</b><small>Live data view</small></div><i id="flow-web" class="flow-state">CONNECTING</i></div><a class="text-link" href="/diagnostics">View connection diagnostics <span>↗</span></a></aside></div>`;
  else if (page === 'telemetry') $('view').innerHTML = `<div class="single-layout">${payloadBlock}<div class="telemetry-context"><div><p class="eyebrow">DEVICE CONTEXT</p><h2 id="telemetry-device">Waiting for device</h2><p id="telemetry-context-note">Device identity and received message count are reported here when available.</p></div><div class="context-count"><span class="eyebrow">MESSAGES RECEIVED</span><strong id="telemetry-count">0</strong></div><a class="text-link" href="/diagnostics">Open diagnostics <span>↗</span></a></div></div>`;
  else $('view').innerHTML = `<div class="diagnostic-layout">${deviceBlock}<section class="card connection-card"><div class="card-head"><div><p class="eyebrow">SYSTEM / CONNECTION CHAIN</p><h2>Link status</h2></div><span class="quiet-tag">LIVE</span></div><div class="diag-chain"><div><span>01</span><b>Web app</b><small>WebSocket to backend</small><strong id="diag-web">Connecting</strong></div><div><span>02</span><b>MQTT broker</b><small>Backend broker session</small><strong id="diag-mqtt">Checking</strong></div><div><span>03</span><b>ESP32</b><small>Recent device telemetry</small><strong id="diag-device">Unknown</strong></div></div></section>${activityBlock}</div>`;
}

function setState(dotId, textId, value, labels = {}) {
  const dot = $(dotId); if (!dot) return;
  dot.className = `dot ${value === 'online' || value === 'connected' ? 'green' : value === 'offline' || value === 'disconnected' ? 'red' : 'unknown'}`;
  const output = $(textId); if (output) output.textContent = labels[value] || value[0].toUpperCase() + value.slice(1);
}
function updateDevice(device) {
  if (!device) return;
  latestDevice = device;
  const empty = $('empty-device'); if (empty) empty.hidden = true;
  if ($('device-id')) $('device-id').textContent = device.device_id;
  if ($('device-kind')) { $('device-kind').hidden = false; $('device-kind').textContent = device.simulated ? 'SIMULATED' : 'PHYSICAL'; }
  if ($('device-panel-status')) { $('device-panel-status').hidden = false; $('device-panel-status').textContent = device.status.toUpperCase(); $('device-panel-status').className = `tag state-${device.status}`; }
  setState('device-dot', 'device-status', device.status, {unknown:'Unknown', online:'Online', offline:'Offline'});
  if ($('device-note')) $('device-note').textContent = device.status === 'online' ? 'Device has recently communicated' : device.status === 'offline' ? 'No recent device communication' : 'Waiting for device message';
  if ($('last-seen')) $('last-seen').textContent = device.last_seen || '—';
  if ($('telemetry-device')) $('telemetry-device').textContent = device.device_id;
  if ($('telemetry-context-note')) $('telemetry-context-note').textContent = `${device.simulated ? 'Simulated' : 'Physical'} device · status ${device.status}`;
  if ($('diag-device')) $('diag-device').textContent = device.status;
  if ($('flow-device')) $('flow-device').textContent = device.status.toUpperCase();
}
function updateMessage(message, total) {
  totalMessages = total ?? totalMessages;
  if ($('message-count')) $('message-count').textContent = totalMessages;
  if ($('telemetry-count')) $('telemetry-count').textContent = totalMessages;
  if (!message) return;
  latestMessage = message;
  if ($('payload-topic')) $('payload-topic').textContent = message.topic;
  if ($('payload-time')) $('payload-time').textContent = message.received_at || '—';
  if ($('latest-at')) $('latest-at').textContent = message.received_at || '—';
  if ($('payload')) $('payload').textContent = message.is_json ? JSON.stringify(message.payload, null, 2) : `Raw payload (not valid JSON):\n${message.raw_payload}`;
}
function updateBroker(connected, configured) {
  setState('mqtt-dot', 'mqtt-status', connected ? 'connected' : 'disconnected', {connected:'Connected', disconnected:configured ? 'Disconnected' : 'Not configured'});
  if ($('mqtt-note')) $('mqtt-note').textContent = configured ? 'Broker connection' : 'Set MQTT_HOST in .env to connect';
  if ($('diag-mqtt')) $('diag-mqtt').textContent = connected ? 'Connected' : configured ? 'Disconnected' : 'Not configured';
  if ($('flow-mqtt')) $('flow-mqtt').textContent = connected ? 'CONNECTED' : configured ? 'DISCONNECTED' : 'NOT CONFIGURED';
}
function addActivity(event, deviceId, at) {
  activity.unshift({event, deviceId, at}); activity.splice(15);
  const count = $('activity-count'); if (count) count.textContent = `${activity.length} EVENTS`;
  const list = $('activity-list'); if (!list) return;
  list.innerHTML = activity.map(item => `<div class="activity-item"><span class="event-mark">${/offline|disconnect/i.test(item.event) ? '−' : /online|connect|telemetry/i.test(item.event) ? '+' : '·'}</span><div><b>${esc(item.event)}${item.deviceId ? ` · ${esc(item.deviceId)}` : ''}</b><small>${esc(item.at || '')}</small></div></div>`).join('') || '<div class="empty-log">System and device events will appear here.</div>';
}
async function refresh() {
  try {
    const paths = ['/api/health', '/api/devices', '/api/messages/latest'];
    const [health, devices, latest] = await Promise.all(paths.map(path => fetch(path).then(r => r.json())));
    updateBroker(health.mqtt_connected, health.mqtt_configured);
    if (!devices.length && $('empty-device')) $('empty-device').hidden = false;
    devices.forEach(updateDevice);
    updateMessage(latest.message, latest.messages_received);
  } catch {}
}
function connect() {
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
  const socket = new WebSocket(`${scheme}://${location.host}/ws`);
  socket.onopen = () => {
    setState('web-dot', 'web-status', 'connected', {connected:'Connected'});
    $('web-note').textContent = 'Live WebSocket session'; $('session-state').textContent = 'CONNECTED';
    if ($('diag-web')) $('diag-web').textContent = 'Connected'; if ($('flow-web')) $('flow-web').textContent = 'CONNECTED';
    addActivity('Website connected to backend', null, new Date().toISOString());
  };
  socket.onmessage = ({data}) => {
    const event = JSON.parse(data);
    if (event.type === 'snapshot') { updateBroker(event.broker.connected, event.broker.configured); if (!event.devices.length && $('empty-device')) $('empty-device').hidden = false; event.devices.forEach(updateDevice); updateMessage(event.latest_message, event.messages_received); }
    if (event.type === 'broker') { updateBroker(event.connected, event.configured); addActivity(event.connected ? 'Backend connected to MQTT' : 'MQTT broker disconnected', null, new Date().toISOString()); }
    if (event.type === 'telemetry') { updateDevice(event.device); updateMessage(event.message, event.messages_received); }
    if (event.type === 'device') updateDevice(event.device);
    if (event.type === 'activity') addActivity(event.event, event.device_id, event.at);
  };
  socket.onclose = () => { setState('web-dot', 'web-status', 'disconnected', {disconnected:'Disconnected'}); $('web-note').textContent = 'Reconnecting to backend'; $('session-state').textContent = 'RECONNECTING'; if ($('diag-web')) $('diag-web').textContent = 'Disconnected'; if ($('flow-web')) $('flow-web').textContent = 'RECONNECTING'; setTimeout(connect, 2000); };
  socket.onerror = () => socket.close();
}
shell(); connect(); refresh(); setInterval(refresh, 10000);
