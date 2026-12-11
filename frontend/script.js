const $ = id => document.getElementById(id);
const activity = [];
let latestMessage = null;
let totalMessages = 0;
const route = location.pathname.replace(/\/$/, '') || '/';
const page = ({'/telemetry':'live','/live':'live','/diagnostics':'diagnostics','/motion':'motion',
  '/ract':'ract','/explorer':'explorer'})[route] || 'overview';
const studio = window.FieldlinkStudio;
const selectedDevice = () => studio?.selected() || '';
const get = async path => {
  const response = await fetch(path, {signal: AbortSignal.timeout(8000)});
  if (!response.ok) throw new Error(`HTTP ${response.status} for ${path}`);
  return response.json();
};
const pageInfo = {
  overview: ['OVERVIEW', 'Vehicle, in context.', 'A live view of the hardware, its connection and the data it sends.'],
  live: ['LIVE MONITOR', 'Signals, as received.', 'Live MQTT telemetry and recent sensor history.'],
  motion: ['MOTION ANALYSIS', 'Explore the motion signals.', 'Compare channels, distributions, and time-based measures.'],
  ract: ['RACT LAB', 'Reconstruction lab', 'Inspect exact outcomes from post-ingest compression.'],
  explorer: ['DATA EXPLORER', 'Inspect the source evidence.', 'Filter records, verify reconstruction, and export decoded data.'],
  diagnostics: ['DIAGNOSTICS', 'Every link, accounted for.', 'Connection health, device identity and the recent event trail.']
};
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

const motionFields = [
  ['accel_x_m_s2', 'Acceleration X', 'm/s²'],
  ['accel_y_m_s2', 'Acceleration Y', 'm/s²'],
  ['accel_z_m_s2', 'Acceleration Z', 'm/s²'],
  ['gyro_x_rad_s', 'Angular velocity X', 'rad/s'],
  ['gyro_y_rad_s', 'Angular velocity Y', 'rad/s'],
  ['gyro_z_rad_s', 'Angular velocity Z', 'rad/s']
];

function shell() {
  const [crumb, title, desc] = pageInfo[page];
  $('crumb').textContent = crumb;
  $('page-title').textContent = title;
  $('page-desc').textContent = desc;
  document.title = `FIELDLINK — ${crumb[0] + crumb.slice(1).toLowerCase()}`;
  document.querySelector(`[data-page="${page}"]`)?.classList.add('active');
  document.querySelector(`[data-page="${page}"]`)?.setAttribute('aria-current', 'page');
  const signal = `<div class="signal-art" aria-label="Signal trace illustration"><div class="signal-label">MOTION / SIGNAL PATH <span>01—03</span></div><svg viewBox="0 0 720 190" role="img" aria-label="Abstract telemetry signal trace"><path class="gridline" d="M0 40H720M0 95H720M0 150H720M90 0V190M270 0V190M450 0V190M630 0V190"/><path class="trace pale" d="M0 107h90l25-1 15-15 20 30 22-70 25 112 22-61 24 5h82l18-1 15-15 20 27 22-49 22 73 20-37 18 2h111"/><path class="trace" d="M0 107h90l25-1 15-15 20 30 22-70 25 112 22-61 24 5h82l18-1 15-15 20 27 22-49 22 73 20-37 18 2h111"/><circle cx="480" cy="107" r="4"/></svg><div class="signal-foot"><span>DEVICE LINK / LIVE</span><span>TRACE IS DECORATIVE · DATA SHOWN BELOW IS LIVE</span></div></div>`;
  const deviceBlock = `<section class="card device-card"><div class="card-head"><div><p class="eyebrow">DEVICE / IDENTIFICATION</p><h2 id="device-id">No device discovered</h2></div><div class="device-tags"><span id="device-kind" class="tag" hidden></span><span id="device-panel-status" class="tag" hidden></span></div></div><div id="empty-device" class="empty-state"><span class="empty-index">01</span><div><h3>Awaiting a device check-in</h3><p>When an ESP32 publishes status or telemetry, its identity and connection details appear here.</p></div></div><div class="metrics"><div><span class="eyebrow">Firmware</span><strong id="firmware-version">Unavailable</strong></div><div><span class="eyebrow">Sensor status</span><strong id="sensor-status">Unavailable</strong><small id="device-signal-details"></small></div><div><span class="eyebrow">LAST SEEN</span><strong id="last-seen">—</strong></div><div><span class="eyebrow">MESSAGES RECEIVED</span><strong class="metric-count" id="message-count">0</strong></div><div><span class="eyebrow">LATEST MESSAGE</span><strong id="latest-at">Awaiting telemetry</strong></div></div></section>`;
  const payloadBlock = `<section class="card payload-card"><div class="card-head"><div><p class="eyebrow">MQTT / PAYLOAD</p><h2>Latest message</h2></div><span class="live-label"><i></i> LIVE FEED</span></div><div class="payload-meta"><div><span class="eyebrow">TOPIC</span><strong id="payload-topic">No MQTT message received</strong></div><div><span class="eyebrow">RECEIVED AT</span><strong id="payload-time">—</strong></div></div><div class="metrics">
    <div><span class="eyebrow">USB input voltage</span><strong id="usb-input-voltage">Unavailable</strong></div>
    <div><span class="eyebrow">USB input current</span><strong id="usb-input-current">Unavailable</strong></div>
    <div><span class="eyebrow">USB input power</span><strong id="usb-input-power">Unavailable</strong></div>
  </div><pre id="payload">Waiting for the first message…</pre><div class="card-foot"><span>PAYLOAD PRESENTED AS RECEIVED</span><span>JSON / RAW</span></div></section>`;
  const motionBlock = `<section class="card"><h2>Live motion</h2><div class="metrics">${motionFields.map(([key, label]) => `<div><span class="eyebrow">${label}</span><strong id="${key}">Unavailable</strong></div>`).join('')}</div></section>`;
  const historyBlock = '<section class="card"><h2>Telemetry history</h2><p>Invalid messages this session <strong id="invalid-count">0</strong></p><p>Last received message <strong id="diagnostic-last">Unavailable</strong></p><ul id="history"><li>Loading history…</li></ul></section>';
  const activityBlock = `<section class="card activity-card"><div class="card-head"><div><p class="eyebrow">EVENT LOG</p><h2>Recent activity</h2></div><span class="event-count" id="activity-count">0 EVENTS</span></div><div id="activity-list" class="activity-list"><div class="empty-log">System and device events will appear here.</div></div></section>`;
  if (page === 'overview') $('view').innerHTML = `<div class="overview-grid"><div class="overview-main">${signal}${deviceBlock}${payloadBlock}</div><aside class="overview-aside"><div class="aside-heading"><p class="eyebrow">CURRENT SESSION</p><h2>From sensor<br>to screen.</h2><p>Three connected layers carry each device reading into this monitor.</p></div><div class="flow-step"><span>01</span><div><b>ESP32</b><small>Physical device</small></div><i id="flow-device" class="flow-state">WAITING</i></div><div class="flow-step"><span>02</span><div><b>MQTT</b><small>Message broker</small></div><i id="flow-mqtt" class="flow-state">CHECKING</i></div><div class="flow-step"><span>03</span><div><b>Dashboard</b><small>Live data view</small></div><i id="flow-web" class="flow-state">CONNECTING</i></div><a class="text-link" href="/diagnostics">View connection diagnostics <span>↗</span></a></aside></div>`;
  else if (page === 'live') $('view').innerHTML = `<div class="single-layout">${payloadBlock}${motionBlock}<div class="telemetry-context"><div><p class="eyebrow">DEVICE CONTEXT</p><h2 id="telemetry-device">Waiting for device</h2><p id="telemetry-context-note">Device identity and received message count are reported here when available.</p></div><div class="context-count"><span class="eyebrow">MESSAGES RECEIVED</span><strong id="telemetry-count">0</strong></div><a class="text-link" href="/diagnostics">Open diagnostics <span>↗</span></a></div></div>`;
  else if (page === 'diagnostics') $('view').innerHTML = `<div class="diagnostic-layout">${deviceBlock}<section class="card connection-card"><div class="card-head"><div><p class="eyebrow">SYSTEM / CONNECTION CHAIN</p><h2>Link status</h2></div><span class="quiet-tag">LIVE</span></div><div class="diag-chain"><div><span>01</span><b>Web app</b><small>WebSocket to backend</small><strong id="diag-web">Connecting</strong></div><div><span>02</span><b>MQTT broker</b><small>Backend broker session</small><strong id="diag-mqtt">Checking</strong></div><div><span>03</span><b>ESP32</b><small>Recent device telemetry</small><strong id="diag-device">Unknown</strong></div></div></section>${activityBlock}${historyBlock}</div>`;
}

function setState(dotId, textId, value, labels = {}) {
  const dot = $(dotId); if (!dot) return;
  dot.className = `dot ${value === 'online' || value === 'connected' ? 'green' : value === 'offline' || value === 'disconnected' ? 'red' : 'unknown'}`;
  const output = $(textId); if (output) output.textContent = labels[value] || value[0].toUpperCase() + value.slice(1);
}
function updateDevice(device) {
  if (!device || (selectedDevice() && selectedDevice() !== device.device_id)) return;
  const status = device.status || 'unknown';
  if ($('firmware-version')) $('firmware-version').textContent = device.firmware_version || 'Unavailable';
  if ($('sensor-status')) {
    const sensors = device.sensors;
    const model = device.latest_reading?.imu_model ?? (sensors?.mpu6050 ? 'MPU6050' : 'Motion IMU');
    const branch = device.latest_reading?.sensor_branch_3v3;
    const diagnostics = $('device-signal-details');
    if (diagnostics) {
      const reading = device.latest_reading;
      diagnostics.textContent = 'RSSI ' + (Number.isFinite(reading?.wifi_rssi_dbm) ? reading.wifi_rssi_dbm + ' dBm' : 'Unavailable') +
        ' · Sequence ' + (reading?.sequence_number ?? reading?.sequence ?? 'Unavailable');
    }
    const powerStatus = branch
      ? `INA219 3.3 V branch ${branch.available ? (branch.trusted ? 'available' : 'diagnostic only') : 'unavailable'}`
      : `INA219 ${sensors?.ina219 ? 'available' : 'unavailable'}`;
    $('sensor-status').textContent = sensors
      ? `${model} ${(sensors.imu ?? sensors.mpu6050) ? 'available' : 'unavailable'} · ${powerStatus}`
      : 'Unavailable';
  }
  const empty = $('empty-device'); if (empty) empty.hidden = true;
  if ($('device-id')) $('device-id').textContent = device.device_id;
  if ($('device-kind')) { $('device-kind').hidden = false; $('device-kind').textContent = device.simulated ? 'SIMULATED' : 'PHYSICAL'; }
  if ($('device-panel-status')) { $('device-panel-status').hidden = false; $('device-panel-status').textContent = status.toUpperCase(); $('device-panel-status').className = `tag state-${status}`; }
  setState('device-dot', 'device-status', status, {unknown:'Unknown', online:'Online', offline:'Offline'});
  if ($('device-note')) $('device-note').textContent = status === 'online' ? 'Device has recently communicated' : status === 'offline' ? 'No recent device communication' : 'Waiting for device message';
  if ($('last-seen')) $('last-seen').textContent = device.last_seen || '—';
  if ($('telemetry-device')) $('telemetry-device').textContent = device.device_id;
  if ($('telemetry-context-note')) $('telemetry-context-note').textContent = `${device.simulated ? 'Simulated' : 'Physical'} device · status ${status}`;
  if ($('diag-device')) $('diag-device').textContent = status;
  if ($('flow-device')) $('flow-device').textContent = status.toUpperCase();
}
function updateUsbInput(power) {
  const measurements = [
    ['usb-input-voltage', power?.usb_input_voltage_v, 'V'],
    ['usb-input-current', power?.usb_input_current_ma, 'mA'],
    ['usb-input-power', power?.usb_input_power_w, 'W']
  ];
  for (const [id, value, unit] of measurements) {
    const field = $(id);
    if (field) field.textContent = Number.isFinite(value) ? `${value} ${unit}` : 'Unavailable';
  }
}
function updateMessage(message, total) {
  const packet = message?.is_json ? message.payload : null;
  const baseline = packet?.schema === 'fieldlink.baseline.v1' ? packet : null;
  updateUsbInput(baseline || (packet?.v === 2 && packet.provenance === 'measured' ? packet.power : null));
  for (const [key, , unit] of motionFields) {
    const field = $(key);
    const value = baseline?.[key];
    if (field) field.textContent = Number.isFinite(value) ? `${value} ${unit}` : 'Unavailable';
  }
  if ($('diagnostic-last')) $('diagnostic-last').textContent = message
    ? `${message.received_at} · ${message.device_id}`
    : 'Unavailable';
  totalMessages = total ?? totalMessages;
  if ($('message-count')) $('message-count').textContent = totalMessages;
  if ($('telemetry-count')) $('telemetry-count').textContent = totalMessages;
  latestMessage = message;
  studio?.onMessage(message);
  if (!message) {
    if ($('payload')) $('payload').textContent = selectedDevice() ? 'Waiting for this device' : 'Waiting for telemetry';
    if ($('payload-topic')) $('payload-topic').textContent = 'No MQTT message received';
    if ($('payload-time')) $('payload-time').textContent = '—';
    if ($('latest-at')) $('latest-at').textContent = '—';
    return;
  }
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
function updateInvalid(count) {
  if ($('invalid-count')) $('invalid-count').textContent = count ?? 0;
}

let historyRequest = 0;
let historyPending = false;

async function refreshHistory({selectionChanged = false} = {}) {
  const list = $('history');
  if (!list || (historyPending && !selectionChanged)) return;
  const request = ++historyRequest;
  historyPending = true;
  if (selectionChanged) list.textContent = 'Loading history…';
  try {
    const chosen = selectedDevice();
    const {readings} = await get('/api/telemetry/history?limit=10' + (chosen ? '&device_id=' + encodeURIComponent(chosen) : ''));
    if (request !== historyRequest) return;
    list.replaceChildren(...readings.map(reading => {
      const item = document.createElement('li');
      const source = reading.device_id.startsWith('ESP32-SIM-') ? 'Simulated' : 'Physical';
      const sequence = reading.payload?.sequence_number ?? reading.payload?.sequence ?? 'Unavailable';
      item.textContent = `${reading.received_at} · ${reading.device_id} · ${source} · Sequence ${sequence}`;
      return item;
    }));
    if (!readings.length) list.textContent = 'No readings stored';
  } catch (error) {
    console.error('Fieldlink telemetry history failed', error);
    if (request === historyRequest) list.textContent = 'History unavailable. Retrying automatically.';
  } finally {
    if (request === historyRequest) historyPending = false;
  }
}

function clearDevice() {
  setState('device-dot', 'device-status', 'unknown');
  $('device-note').textContent = 'Waiting for device message';
  const fields = {
    'device-id': selectedDevice() ? 'Waiting for this device' : 'No device discovered',
    'firmware-version': 'Unavailable', 'sensor-status': 'Unavailable',
    'last-seen': '—', 'device-signal-details': 'RSSI Unavailable · Sequence Unavailable',
    'telemetry-device': 'Waiting for device',
    'telemetry-context-note': 'Device identity and received message count appear here when available.',
    'diag-device': 'Unknown', 'flow-device': 'WAITING'
  };
  for (const [id, value] of Object.entries(fields)) if ($(id)) $(id).textContent = value;
  for (const id of ['device-kind', 'device-panel-status']) if ($(id)) $(id).hidden = true;
  if ($('empty-device')) $('empty-device').hidden = false;
}

let snapshotDevices = [];
let snapshotMessage = null;
let snapshotCount = 0;
let snapshotRevision = 0;
let refreshPending = false;
let active = false;
const unavailable = new Set();
const startupErrors = [];

function showWorkspaceStatus(loading = false) {
  const status = $('workspace-status');
  const messages = [...startupErrors];
  if (unavailable.size) messages.push(`Could not load ${[...unavailable].join(', ')}. Retrying automatically.`);
  status.textContent = messages.join(' ') || (loading ? 'Loading connection and device data…' : '');
  status.dataset.state = messages.length ? 'error' : 'loading';
  status.hidden = !status.textContent;
}

async function refresh() {
  if (refreshPending || !active) return;
  refreshPending = true;
  const revision = snapshotRevision;
  async function load(label, path, apply) {
    try {
      const data = await get(path);
      if (!active) return;
      if (revision === snapshotRevision) apply(data);
      unavailable.delete(label);
    } catch (error) {
      if (!active || revision !== snapshotRevision) return;
      if (!unavailable.has(label)) console.error(`Fieldlink could not load ${label}`, error);
      unavailable.add(label);
      if (label === 'connection status') {
        setState('mqtt-dot', 'mqtt-status', 'unknown', {unknown:'Unavailable'});
        $('mqtt-note').textContent = 'Backend health request failed';
        if ($('diag-mqtt')) $('diag-mqtt').textContent = 'Unavailable';
        if ($('flow-mqtt')) $('flow-mqtt').textContent = 'UNAVAILABLE';
      }
    }
    showWorkspaceStatus();
  }
  try {
    await Promise.all([
      load('connection status', '/api/health', health => {
        if (typeof health?.mqtt_connected !== 'boolean') throw new Error('Missing broker status');
        updateBroker(health.mqtt_connected, health.mqtt_configured);
        updateInvalid(health.invalid_messages);
      }),
      load('devices', '/api/devices', rows => {
        studio?.devices(rows);
        if (!Array.isArray(rows)) throw new Error('Expected a device list');
        snapshotDevices = rows;
        renderSnapshot();
      }),
      load('latest telemetry', '/api/messages/latest', latest => {
        if (!latest || typeof latest !== 'object' || !('message' in latest)) throw new Error('Missing latest message');
        snapshotMessage = latest.message;
        snapshotCount = latest.messages_received ?? 0;
        renderSnapshot();
      }),
      refreshHistory()
    ]);
  } finally {
    refreshPending = false;
  }
}

function renderSnapshot() {
  const filter = selectedDevice();
  const device = snapshotDevices.find(row => row.device_id === (filter || snapshotMessage?.device_id))
    || (!filter ? snapshotDevices.at(-1) : null);
  if (device) updateDevice(device);
  else clearDevice();
  if (!filter || snapshotMessage?.device_id === filter) {
    updateMessage(snapshotMessage, filter ? device?.message_count ?? 0 : snapshotCount);
  } else if (device?.latest_reading) {
    updateMessage({payload: device.latest_reading, is_json: true,
      received_at: device.last_seen, device_id: filter, topic: 'devices/' + filter + '/telemetry'}, device.message_count ?? 0);
  } else {
    updateMessage(null, 0);
  }
}

function rememberDevice(device) {
  const index = snapshotDevices.findIndex(row => row.device_id === device.device_id);
  if (index === -1) snapshotDevices.push(device);
  else snapshotDevices[index] = device;
  studio?.devices(snapshotDevices);
}

function receive({data}) {
  try {
    const event = JSON.parse(data);
    if (event.type === 'invalid') updateInvalid(event.invalid_messages);
    if (event.type === 'snapshot') {
      if (!Array.isArray(event.devices) || !event.broker) throw new Error('Incomplete WebSocket snapshot');
      ++snapshotRevision;
      snapshotDevices = event.devices;
      snapshotMessage = event.latest_message;
      snapshotCount = event.messages_received ?? 0;
      updateInvalid(event.invalid_messages);
      updateBroker(event.broker.connected, event.broker.configured);
      studio?.devices(snapshotDevices);
      renderSnapshot();
      unavailable.clear();
      showWorkspaceStatus();
    }
    if (event.type === 'broker') {
      updateBroker(event.connected, event.configured);
      addActivity(event.connected ? 'Backend connected to MQTT' : 'MQTT broker disconnected', null, new Date().toISOString());
    }
    if (event.type === 'telemetry') {
      if (!event.device || !event.message) throw new Error('Incomplete WebSocket telemetry event');
      ++snapshotRevision;
      rememberDevice(event.device);
      snapshotMessage = event.message;
      snapshotCount = event.messages_received ?? snapshotCount;
      const chosen = selectedDevice();
      if (!chosen || chosen === event.device.device_id) {
        updateDevice(event.device);
        updateMessage(event.message, chosen ? event.device.message_count : snapshotCount);
        refreshHistory();
      }
      studio?.onTelemetry(event);
    }
    if (event.type === 'device' && event.device) {
      ++snapshotRevision;
      rememberDevice(event.device);
      if (event.device.device_id === (selectedDevice() || latestMessage?.device_id) ||
          (!selectedDevice() && !latestMessage)) updateDevice(event.device);
    }
    if (event.type === 'activity') addActivity(event.event, event.device_id, event.at);
  } catch (error) {
    console.error('Fieldlink WebSocket message failed', error);
  }
}

let socket, retryTimer, refreshTimer;

function retrySocket() {
  setState('web-dot', 'web-status', 'disconnected');
  $('web-note').textContent = 'Reconnecting to backend';
  $('session-state').textContent = 'RECONNECTING';
  if ($('diag-web')) $('diag-web').textContent = 'Disconnected';
  if ($('flow-web')) $('flow-web').textContent = 'RECONNECTING';
  retryTimer = setTimeout(connect, 2000);
}

function connect() {
  clearTimeout(retryTimer);
  if (!active || socket) return;
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
  let current;
  try {
    current = new WebSocket(`${scheme}://${location.host}/ws`);
  } catch (error) {
    console.error('Fieldlink WebSocket could not start', error);
    retrySocket();
    return;
  }
  socket = current;
  current.onopen = () => {
    setState('web-dot', 'web-status', 'connected');
    $('web-note').textContent = 'Live WebSocket session';
    $('session-state').textContent = 'CONNECTED';
    if ($('diag-web')) $('diag-web').textContent = 'Connected';
    if ($('flow-web')) $('flow-web').textContent = 'CONNECTED';
    addActivity('Website connected to backend', null, new Date().toISOString());
  };
  current.onmessage = receive;
  current.onclose = ({code, reason}) => {
    if (socket !== current) return;
    socket = null;
    if (!active) return;
    if (code !== 1000) console.warn('Fieldlink WebSocket closed', code, reason);
    retrySocket();
  };
  current.onerror = error => {
    console.warn('Fieldlink WebSocket connection failed', error);
  };
}

function start() {
  if (active) return;
  active = true;
  refresh();
  connect();
  refreshTimer = setInterval(refresh, 10000);
}

shell();
try {
  if (!studio) throw new Error('Studio script did not load');
  studio.mount(page);
} catch (error) {
  console.error('Fieldlink studio could not start', error);
  startupErrors.push('Additional workspace panels are unavailable. Reload to retry.');
}
showWorkspaceStatus(true);
start();

window.addEventListener('fieldlink-device-change', () => {
  renderSnapshot();
  refreshHistory({selectionChanged:true});
});
window.addEventListener('pagehide', () => {
  active = false;
  clearInterval(refreshTimer);
  clearTimeout(retryTimer);
  if (socket) {
    socket.onopen = socket.onmessage = socket.onclose = socket.onerror = null;
    socket.close();
    socket = null;
  }
});
window.addEventListener('pageshow', event => {
  if (event.persisted) start();
});
