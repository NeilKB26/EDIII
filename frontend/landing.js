(() => {
  'use strict';

  const byId = id => document.getElementById(id);
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  const finePointer = matchMedia('(pointer: fine)');
  const fields = [
    ['accel_x_m_s2', 'Accel X', 'm/s²'], ['accel_y_m_s2', 'Accel Y', 'm/s²'],
    ['accel_z_m_s2', 'Accel Z', 'm/s²'], ['gyro_x_rad_s', 'Gyro X', 'rad/s'],
    ['gyro_y_rad_s', 'Gyro Y', 'rad/s'], ['gyro_z_rad_s', 'Gyro Z', 'rad/s'],
  ];
  const format = new Intl.NumberFormat(undefined, {maximumFractionDigits: 3});
  const devices = new Map();
  let socket;
  let connected = false;
  let reachability = 'pending';
  let timer;
  let retry = 1000;
  let stopped = false;
  let revision = 0;

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  const axisOutputs = fields.map(([key, label, units]) => {
    const cell = element('div', undefined, 'preview-axis');
    const value = element('strong', 'Unavailable');
    cell.append(element('span', label), value, element('small', units));
    byId('landing-motion-values').append(cell);
    return {key, value};
  });

  function renderPreview() {
    const sorted = Array.from(devices.values()).sort((a, b) =>
      Number(b.status === 'online') - Number(a.status === 'online')
      || Number(Boolean(a.simulated)) - Number(Boolean(b.simulated))
      || String(b.last_seen || '').localeCompare(String(a.last_seen || '')));
    const device = sorted[0];
    const status = byId('landing-live-status');
    const pending = reachability === 'pending';
    const unavailable = !connected && reachability === 'error';
    const online = device?.status === 'online' && !unavailable;

    status.dataset.state = online ? 'online' : pending ? 'pending' : 'offline';
    status.textContent = online ? (connected ? 'Live' : 'Online at last check')
      : pending ? 'Connecting' : unavailable ? 'Disconnected' : device ? 'Offline' : 'No device';
    byId('landing-device').textContent = device?.device_id || 'No device discovered';
    const source = byId('landing-source');
    source.hidden = !device;
    source.textContent = device ? (device.simulated ? 'SIMULATED' : 'PHYSICAL') : '';

    const reading = device?.latest_reading;
    const hasMotion = reading && axisOutputs.some(({key}) => Number.isFinite(reading[key]));
    const note = byId('landing-live-note');
    if (unavailable) note.textContent = 'The backend is unreachable. Live updates are paused.';
    else if (pending && !device) note.textContent = 'Waiting for a device snapshot.';
    else if (!device) note.textContent = 'No physical or simulated device is reporting telemetry.';
    else if (device.simulated) {
      note.textContent = 'No physical device is online. ' +
        (hasMotion ? 'The values below are simulated.' : 'The simulator has no motion readings for this sample.');
    } else if (!online) note.textContent = hasMotion
      ? 'The physical device is offline. Showing its last received motion sample.'
      : 'The physical device is offline and has no motion readings.';
    else note.textContent = hasMotion ? 'Latest motion sample from the physical device.'
      : 'The physical device is online. Motion readings are unavailable.';

    for (const {key, value} of axisOutputs) {
      const text = Number.isFinite(reading?.[key]) ? format.format(reading[key]) : 'Unavailable';
      if (value.textContent !== text) value.textContent = text;
    }
    const lastSeen = Date.parse(device?.last_seen || '');
    byId('landing-received').textContent = Number.isFinite(lastSeen) ? 'Last seen ' + new Date(lastSeen).toLocaleString() : '';
  }

  async function fetchJson(url) {
    const response = await fetch(url, {headers: {'Accept':'application/json'}});
    if (!response.ok) throw new Error('HTTP ' + response.status);
    return response.json();
  }

  async function snapshot() {
    const mark = revision;
    try {
      const rows = await fetchJson('/api/devices');
      if (stopped || mark !== revision || !Array.isArray(rows)) return;
      devices.clear();
      for (const device of rows) devices.set(device.device_id, device);
      reachability = 'ready';
    } catch {
      if (stopped || mark !== revision || connected) return;
      reachability = 'error';
    }
    renderPreview();
  }

  function connect() {
    if (stopped) return;
    const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
    socket = new WebSocket(protocol + '//' + location.host + '/ws');
    socket.addEventListener('open', () => {
      connected = true;
      retry = 1000;
      reachability = 'ready';
      renderPreview();
    });
    socket.addEventListener('message', event => {
      let packet;
      try { packet = JSON.parse(event.data); } catch { return; }
      if (packet.type === 'snapshot' && Array.isArray(packet.devices)) {
        devices.clear();
        for (const device of packet.devices) devices.set(device.device_id, device);
      } else if ((packet.type === 'telemetry' || packet.type === 'device') && packet.device) {
        devices.set(packet.device.device_id, packet.device);
      } else return;
      revision++;
      renderPreview();
    });
    socket.addEventListener('error', () => socket.close());
    socket.addEventListener('close', () => {
      connected = false;
      if (stopped) return;
      snapshot();
      timer = setTimeout(connect, retry);
      retry = Math.min(retry * 2, 12000);
      renderPreview();
    });
  }

  function renderBenchmarks(results) {
    const target = byId('landing-benchmarks');
    target.replaceChildren();
    for (const [index, result] of results.entries()) {
      const group = element('section', undefined, 'bench-group');
      group.append(element('h3', index === 0 ? 'Synthetic test datasets' : 'Physical device · stored motion'));
      if (result.status === 'rejected') {
        group.append(element('p', 'Recorded results are unavailable.'));
      } else if (index === 0) {
        const rows = result.value.filter(row => row.provenance === 'SYNTHETIC' && row.verified &&
          Number.isFinite(row.raw_packet_bytes) && Number.isFinite(row.packet_bytes) && Number.isFinite(row.savings_percent));
        if (!rows.length) group.append(element('p', 'No verified synthetic results are available.'));
        else {
          group.append(element('p', 'Complete packet sizes, including metadata. Raw → encoded.'));
          const table = element('div', undefined, 'bench-table');
          for (const row of rows) table.append(benchmarkRow(row.dataset.replaceAll('-', ' '),
            row.raw_packet_bytes, row.packet_bytes, row.savings_percent));
          group.append(table);
        }
      } else {
        const study = result.value;
        const raw = study.numeric_bytes?.raw;
        const encoded = study.numeric_bytes?.encoded;
        if (study.numeric_verified && Number.isFinite(raw) && raw > 0 && Number.isFinite(encoded)) {
          group.append(element('p', format.format(study.frames) + ' historical physical frames. Numeric representation only. Original wire bytes were unavailable.'));
          const table = element('div', undefined, 'bench-table');
          table.append(benchmarkRow('Stored motion', raw, encoded, (1 - encoded / raw) * 100));
          group.append(table);
        } else group.append(element('p', 'No verified historical numeric result is available.'));
      }
      target.append(group);
    }
  }

  function benchmarkRow(label, raw, encoded, savings) {
    const row = element('div', undefined, 'bench-row');
    row.append(element('strong', label), element('span', format.format(raw) + ' → ' + format.format(encoded) + ' B', 'bench-size'),
      element('span', format.format(savings) + '%', 'bench-savings'));
    return row;
  }

  function motion() {
    const scene = document.querySelector('.hero-scene');
    if (!('IntersectionObserver' in window)) return;
    const observeScene = new IntersectionObserver(([entry]) => {
      scene.classList.toggle('is-moving', entry.isIntersecting && !reducedMotion.matches);
    });
    observeScene.observe(scene);
    if (reducedMotion.matches) return;

    document.documentElement.classList.add('has-reveals');
    const reveal = new IntersectionObserver(entries => {
      for (const entry of entries) if (entry.isIntersecting) {
        entry.target.classList.add('is-revealed');
        reveal.unobserve(entry.target);
      }
    }, {threshold: .08});
    document.querySelectorAll('[data-reveal]').forEach(node => reveal.observe(node));

    const hero = document.querySelector('.hero');
    let frame;
    hero.addEventListener('pointermove', event => {
      if (reducedMotion.matches || !finePointer.matches) return;
      const box = hero.getBoundingClientRect();
      const x = ((event.clientX - box.left) / box.width - .5) * 2;
      const y = ((event.clientY - box.top) / box.height - .5) * 2;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        scene.style.setProperty('--road-x', x * -3 + 'px');
        scene.style.setProperty('--road-y', y * -3 + 'px');
        scene.style.setProperty('--car-x', x * 9 + 'px');
        scene.style.setProperty('--car-y', y * 7 + 'px');
      });
    }, {passive: true});
    hero.addEventListener('pointerleave', () => {
      cancelAnimationFrame(frame);
      scene.removeAttribute('style');
    });
    reducedMotion.addEventListener('change', () => {
      cancelAnimationFrame(frame);
      scene.removeAttribute('style');
      if (reducedMotion.matches) scene.classList.remove('is-moving');
    });
  }

  window.addEventListener('pagehide', () => {
    stopped = true;
    clearTimeout(timer);
    socket?.close();
  });
  window.addEventListener('pageshow', event => {
    if (!event.persisted) return;
    stopped = false;
    snapshot();
    connect();
  });

  snapshot();
  connect();
  motion();
  Promise.allSettled([fetchJson('/api/ract/benchmarks'),
    fetchJson('/static/landing-art/historical-benchmark.json')]).then(renderBenchmarks);
})();
