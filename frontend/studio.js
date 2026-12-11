/* Shared presentation and bounded SVG chart primitives. The monitor owns the socket. */
window.FieldlinkStudio = (() => {
  const node = id => document.getElementById(id);
  const names = ['accel_x_m_s2','accel_y_m_s2','accel_z_m_s2','gyro_x_rad_s','gyro_y_rad_s','gyro_z_rad_s'];
  const labels = ['Ax','Ay','Az','Gx','Gy','Gz'];
  const colors = ['#d54710','#22221f','#777168','#af4d20','#383536','#887664'];
  const fmt = value => Number.isFinite(value) ? value.toLocaleString(undefined,{maximumFractionDigits:3}) : 'Unavailable';
  const safe = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const get = async (path, init) => {
    const response = await fetch(path, {signal:AbortSignal.timeout(8000), ...init});
    if (!response.ok) throw new Error('HTTP ' + response.status + ' for ' + path);
    return response.json();
  };
  let selected = '';
  try {
    selected = localStorage.getItem('fieldlink-device') || '';
  } catch (error) {
    console.warn('Fieldlink device selection could not be restored', error);
  }
  const filter = () => selected ? '&device_id=' + encodeURIComponent(selected) : '';
  const notice = 'Compression runs after MQTT ingestion. Savings apply to archive and export representation size.';
  const car = '<svg class="studio-car" viewBox="0 0 630 220" role="img" aria-label="Decorative isometric RC car illustration">' +
    '<defs><pattern id="studio-grid" width="24" height="24" patternUnits="userSpaceOnUse"><path d="M24 0H0V24" stroke="#383734" fill="none"/></pattern></defs>' +
    '<rect width="630" height="220" fill="url(#studio-grid)"/><path d="M0 174h88l85-51h129l93 54h240" fill="none" stroke="#d5572a" stroke-width="2"/>' +
    '<g class="studio-car-body"><path d="m198 118 104-59 145 42-104 61z" fill="#f06427"/><path d="m198 118 145 44v22l-145-44z" fill="#9b3c1e"/>' +
    '<path d="m343 162 104-61v23l-104 60z" fill="#ba4b25"/><path d="m252 103 52-32 74 22-54 33z" fill="#252522" stroke="#e3916d"/>' +
    '<path d="m225 148 18 6v15l-18-5zm85 25 20 6v16l-20-5zm74-15 18-11v18l-18 10zm46-27 15-9v16l-15 10z" fill="#e4ddd0" stroke="#201f1e"/></g>' +
    '<text x="24" y="29" fill="#c3bcb2" font-size="10">FIELDLINK / RC PLATFORM</text></svg>';
  function section(title, html) {
    const part = document.createElement('section');
    part.className = 'studio-section';
    part.innerHTML = '<h2>' + title + '</h2>' + html;
    node('view').append(part);
  }
  function devices(rows) {
    const select = node('studio-device');
    if (!select) return;
    const options = rows.map(row => new Option(row.device_id +
      (row.simulated ? ' · simulated' : ' · physical'),row.device_id));
    if (selected && !options.some(option => option.value === selected)) {
      options.unshift(new Option(selected + ' · not currently discovered', selected));
    }
    if (Array.from(select.options).slice(1).map(option => option.text).join() !== options.map(option => option.text).join()) {
      select.replaceChildren(new Option('All devices',''), ...options);
    }
    select.value = selected;
  }
  function state(target, message, kind) {
    target.textContent = message;
    target.dataset.state = kind;
    target.classList.add('studio-state');
  }
  function clearState(target) {
    delete target.dataset.state;
    target.classList.remove('studio-state');
  }
  function fail(target, message, error) {
    console.error('Fieldlink ' + message, target.id || target.className, error);
    state(target, message, 'error');
  }
  function chart(id, makeSeries, options) {
    const target = node(id);
    if (!target) return;
    try {
      drawChart(target, typeof makeSeries === 'function' ? makeSeries() : makeSeries, options);
    } catch (error) {
      fail(target, 'Chart unavailable.', error);
    }
  }
  function drawChart(target, series, {time=false,axis=''} = {}) {
    const points = series.flatMap(line => line.points.filter(point => Number.isFinite(point.y) && Number.isFinite(point.x)));
    target.replaceChildren();
    if (!points.length) { state(target, 'No measurements for this selection', 'empty'); return; }
    clearState(target);
    const left=65, right=625, top=15, bottom=176;
    const xmin=Math.min(...points.map(point=>point.x)), xmax=Math.max(...points.map(point=>point.x));
    let ymin=Math.min(...points.map(point=>point.y)), ymax=Math.max(...points.map(point=>point.y));
    if (ymin===ymax) { ymin-=1; ymax+=1; }
    const x=value=>left+(value-xmin)/(xmax-xmin||1)*(right-left);
    const y=value=>bottom-(value-ymin)/(ymax-ymin)*(bottom-top);
    const ns='http://www.w3.org/2000/svg', svg=document.createElementNS(ns,'svg');
    svg.setAttribute('viewBox','0 0 640 205'); svg.setAttribute('role','img'); svg.setAttribute('aria-label',axis || 'Data chart');
    const add=(kind,attributes,text)=>{
      const item=document.createElementNS(ns,kind);
      for(const key in attributes) item.setAttribute(key,attributes[key]);
      if (text!==undefined) item.textContent=text;
      svg.append(item);
      return item;
    };
    for(let i=0;i<5;i++){
      const value=ymin+(ymax-ymin)*i/4;
      add('line',{x1:left,x2:right,y1:y(value),y2:y(value),stroke:'#dedad1'});
      add('text',{x:left-5,y:y(value)+3,'text-anchor':'end'},fmt(value));
    }
    for(let i=0;i<3;i++){
      const value=xmin+(xmax-xmin)*i/2;
      add('text',{x:left+(right-left)*i/2,y:195,'text-anchor':['start','middle','end'][i]},
          time ? new Date(value).toLocaleTimeString() : fmt(value));
      if(xmin===xmax) break;
    }
    series.forEach((line,index)=>{
      let path='', gap=true; const color=line.color || colors[index%colors.length];
      line.points.forEach(point=>{
        if(!Number.isFinite(point.y)||!Number.isFinite(point.x)){gap=true;return;}
        path+=(gap?'M':'L')+x(point.x)+' '+y(point.y)+' ';
        if(gap) add('circle',{cx:x(point.x),cy:y(point.y),r:2.6,fill:color});
        gap=false;
      });
      add('path',{d:path,stroke:color,fill:'none','stroke-width':2});
    });
    const cross=add('line',{x1:left,x2:left,y1:top,y2:bottom,stroke:'#887d70','stroke-dasharray':'4 3',visibility:'hidden'});
    const caption=document.createElement('div');
    const legend=series.map((line,index)=>'<span style="color:'+(line.color||colors[index%colors.length])+'">●</span> '+safe(line.name)).join(' · ');
    caption.innerHTML=legend;
    svg.addEventListener('pointermove',event=>{
      const rect=svg.getBoundingClientRect(), px=(event.clientX-rect.left)/rect.width*640;
      const wanted=xmin+(px-left)/(right-left)*(xmax-xmin);
      const nearest=points.reduce((best,point)=>Math.abs(point.x-wanted)<Math.abs(best.x-wanted)?point:best);
      cross.setAttribute('x1',x(nearest.x));cross.setAttribute('x2',x(nearest.x));cross.setAttribute('visibility','visible');
      caption.textContent=(time?new Date(nearest.x).toLocaleTimeString():fmt(nearest.x))+' · '+series.map(line=>
        line.name+' '+fmt(line.points.find(point=>point.x===nearest.x)?.y)).join(' · ');
    });
    svg.addEventListener('pointerleave',()=>{cross.setAttribute('visibility','hidden');caption.innerHTML=legend;});
    target.append(svg,caption);
  }
  function mountBranch() {
    const metrics = [
      ['voltage_v', 'Bus voltage', 'V', 3],
      ['shunt_voltage_mv', 'Shunt voltage', 'mV', 3],
      ['current_ma', 'Branch current', 'mA', 2],
      ['power_mw', 'Branch power', 'mW', 2]
    ];
    section('INA219 sensor branch',
      '<div class="branch-controls"><label>Source <select id="branch-mode"><option value="physical">Physical telemetry</option>' +
      '<option value="demo">Demonstration</option></select></label><span id="branch-demo-label" class="branch-demo-label" hidden>' +
      'Demonstration data · browser only</span></div>' +
      '<div class="studio-summary branch-metrics">' + metrics.map(([key,label,unit]) =>
        '<article><h3>' + label + ' <span>(' + unit + ')</span></h3><output class="studio-big" id="branch-' + key + '">Unavailable</output></article>'
      ).join('') + '</div><p id="branch-status" class="studio-state" role="status">Waiting for trusted physical branch telemetry.</p>' +
      '<h3>Power flow</h3><ol class="branch-flow"><li><strong>ESP32</strong><span>3.3 V rail</span></li>' +
      '<li><strong>INA219</strong><span>VIN+</span></li><li><strong>INA219</strong><span>VIN−</span></li>' +
      '<li><strong>Sensor branch</strong><span>MPU6500 + potentiometer</span></li></ol>' +
      '<p class="branch-supply">The ESP32 3.3 V rail also feeds INA219 VCC directly. Measurements cover the sensor branch only.</p>' +
      '<div class="branch-controls"><h3>Measurement history</h3><label>Metric <select id="branch-metric">' +
      metrics.map(([key,label,unit]) => '<option value="' + key + '"' + (key === 'power_mw' ? ' selected' : '') +
        '>' + label + ' (' + unit + ')</option>').join('') + '</select></label></div><div id="branch-history" class="studio-plot"></div>');
    const mode = node('branch-mode');
    const limit = 60;
    const period = 2000;
    let physical = null, history = [], demo = [], timer, deviceId, lastMessage;

    function append(rows, reading) {
      rows.push(reading);
      if (rows.length > limit) rows.shift();
    }

    function sample(timestamp) {
      const phase = timestamp / 1000;
      const current = 6 + 0.65 * Math.sin(phase / 16) + 0.15 * Math.sin(phase / 6);
      const shunt = 0.1 * current;
      const bus = 3.3 + 0.008 * Math.sin(phase / 23) - shunt / 1000;
      return {timestamp, voltage_v:bus, shunt_voltage_mv:shunt, current_ma:current, power_mw:bus * current};
    }

    function draw() {
      const illustrative = mode.value === 'demo';
      const reading = illustrative ? demo.at(-1) : physical;
      node('branch-demo-label').hidden = !illustrative;
      for (const [key,,,precision] of metrics) {
        node('branch-' + key).textContent = Number.isFinite(reading?.[key])
          ? reading[key].toLocaleString(undefined, {minimumFractionDigits:precision, maximumFractionDigits:precision})
          : 'Unavailable';
      }
      node('branch-status').textContent = illustrative ? 'Illustrative readings for a nominal 0.1 Ω shunt.'
        : physical ? 'Latest trusted branch reading · ' + deviceId + ' · ' + new Date(physical.timestamp).toLocaleString()
        : 'Physical branch measurements unavailable. Waiting for trusted telemetry.';
      const metric = metrics.find(([key]) => key === node('branch-metric').value);
      const [key,label,unit] = metric;
      chart('branch-history', [{name:label + ' (' + unit + ')', points:(illustrative ? demo : history).map(row =>
        ({x:row.timestamp,y:row[key]}))}], {time:true,axis:(illustrative ? 'Demonstration ' : 'Physical ') + label + ' history'});
    }

    function updateTimer() {
      clearInterval(timer);
      if (mode.value !== 'demo' || document.hidden) return;
      timer = setInterval(() => { append(demo, sample(Date.now())); draw(); }, period);
    }

    mode.addEventListener('change', () => {
      if (mode.value === 'demo') {
        const now = Date.now();
        demo = Array.from({length:limit}, (_, index) => sample(now - (limit - 1 - index) * period));
      }
      updateTimer();
      draw();
    });
    node('branch-metric').addEventListener('change', draw);
    document.addEventListener('visibilitychange', updateTimer);
    window.addEventListener('pagehide', () => clearInterval(timer));
    window.addEventListener('pageshow', updateTimer);
    draw();

    return message => {
      const packet = message?.payload;
      const source = packet?.schema === 'fieldlink.baseline.v1' && packet.simulated === false ? message.device_id : null;
      const sourceChanged = deviceId !== source;
      if (sourceChanged) {
        history = [];
        lastMessage = null;
        deviceId = source;
      }
      const branch = packet?.sensor_branch_3v3;
      const timestamp = Date.parse(message?.received_at);
      const identity = source && [message.received_at, packet.sequence_number].join('/');
      const values = [branch?.voltage_v, branch?.shunt_voltage_mv, branch?.current_ma, branch?.power_w];
      physical = source && branch?.available === true && branch.trusted === true &&
        Number.isFinite(timestamp) && values.some(Number.isFinite)
        ? {timestamp, voltage_v:values[0], shunt_voltage_mv:values[1], current_ma:values[2],
           power_mw:Number.isFinite(values[3]) ? values[3] * 1000 : null}
        : null;
      if (!sourceChanged && identity === lastMessage) return;
      lastMessage = identity;
      if (physical) append(history, physical);
      if (mode.value === 'physical') draw();
    };
  }

  const context={node,names,labels,fmt,safe,get,section,chart,filter,notice,state,clearState,fail,selected:()=>selected};
  let motion, lab, branch, mounted=false;
  function mountPanel(label, factory, page) {
    try {
      return factory(context,page);
    } catch (error) {
      console.error('Fieldlink ' + label + ' could not start', error);
      section(label, '<p class="studio-state" data-state="error" role="status">This panel is unavailable. Reload to retry.</p>');
      return null;
    }
  }
  function mount(page) {
    if (mounted) return;
    mounted = true;
    if(page==='overview') section('From source bytes to verified records','<div class="studio-hero">'+car+
      '<div><h3>Inspect the evidence</h3><p>'+notice+'</p><a href="/ract">Open RACT Lab</a><a href="/explorer">Inspect exports</a></div></div>');
    if (page==='live') branch = mountPanel('INA219 sensor branch', mountBranch, page);
    if (['overview','live','motion'].includes(page)) motion = mountPanel('Motion signals', window.fieldlinkMotion, page);
    if (['overview','ract','explorer','diagnostics'].includes(page)) lab = mountPanel('RACT evidence', window.fieldlinkLab, page);
    node('studio-device').addEventListener('change',event=>{
      selected=event.target.value;
      try {
        localStorage.setItem('fieldlink-device',selected);
      } catch (error) {
        console.warn('Fieldlink device selection could not be saved', error);
      }
      window.dispatchEvent(new Event('fieldlink-device-change'));
      motion?.refresh(true);
      lab?.refresh();
    });
  }
  function onMessage(message) {
    try {
      branch?.(message);
    } catch (error) {
      const status=node('branch-status');
      if (status) fail(status, 'Branch display unavailable.', error);
    }
  }
  return {mount,devices,selected:()=>selected,onMessage,onTelemetry:event=>motion?.receive(event)};
})();
