window.fieldlinkMotion = ({node,names,labels,fmt,safe,get,section,chart,filter,state,clearState,fail,selected}, page) => {
  if (!['live','motion','overview'].includes(page)) return null;
  let paused=false, records=[], duringFetch=[], version=0, animation, latestFetch=0, pending=false;
  const plots=['studio-motion-chart','studio-histogram','studio-rolling','studio-variance','studio-jerk'];
  const note=()=>node('studio-motion-note');
  function convert(row) {
    return {device:row.device_id, t:Date.parse(row.received_at), sequence:row.payload?.sequence_number ?? row.payload?.sequence,
      uptime:row.payload?.uptime_ms, values:names.map(name=>Number.isFinite(row.payload?.[name])?row.payload[name]:null)};
  }
  function stats(values) {
    const clean=values.filter(Number.isFinite);
    if(!clean.length) return {};
    const mean=clean.reduce((a,b)=>a+b,0)/clean.length;
    return {mean,min:Math.min(...clean),max:Math.max(...clean),
      variance:clean.reduce((sum,value)=>sum+(value-mean)**2,0)/clean.length};
  }
  section('Motion signals','<div class="studio-controls"><button id="studio-pause">Pause live</button>'+
    '<label>Time range <select id="studio-range"><option value="0">Latest 240 samples</option><option value="30">30 seconds</option>'+
    '<option value="120">2 minutes</option><option value="600">10 minutes</option></select></label>'+
    '<label>Signal <select id="studio-signal"><option value="0">Acceleration</option><option value="3">Angular velocity</option></select></label>'+
    ['X','Y','Z','Magnitude'].map((label,index)=>'<label><input class="studio-axis" type="checkbox" value="'+index+'" checked> '+label+'</label>').join('')+
    '</div><p id="studio-motion-note" class="studio-state" data-state="loading" role="status">Loading measurements…</p><div class="studio-plot" id="studio-motion-chart"></div><p id="studio-motion-stats"></p>');
  if(page==='motion') section('Motion analysis','<div class="studio-controls"><label>Histogram <select id="studio-distribution"><option value="3">Magnitude</option>'+
    '<option value="0">X</option><option value="1">Y</option><option value="2">Z</option></select></label></div>'+
    '<div class="studio-grid"><article><h3>Distribution</h3><div id="studio-histogram" class="studio-plot"></div></article>'+
    '<article><h3>Rolling mean</h3><div id="studio-rolling" class="studio-plot"></div></article>'+
    '<article><h3>Rolling variance</h3><div id="studio-variance" class="studio-plot"></div></article>'+
    '<article><h3>Jerk</h3><p>Magnitude of Δ acceleration / Δ device uptime in seconds. Adjacent sequences only.</p>'+
    '<div id="studio-jerk" class="studio-plot"></div></article></div>'+
    '<div class="studio-imu" aria-hidden="true"><i></i><i></i><i></i></div><h3>Motion events</h3><label>Magnitude threshold <input type="number" id="studio-event-threshold" min="0" value="15"></label>'+
    '<p>Demonstration rule v1 applies the chosen signal and its units. Motion gaps indicate unavailable samples.</p><ul id="studio-events"></ul>');

  function draw() {
    try {
      render();
    } catch (error) {
      fail(note(), 'Motion controls or measurements could not be displayed.', error);
    }
  }
  function render() {
    if (!records.length && pending && note().dataset.state === 'loading') return;
    const active=selected()||records.at(-1)?.device;
    let rows=records.filter(row=>row.device===active&&Number.isFinite(row.t));
    const end=rows.at(-1)?.t, range=Number(node('studio-range').value);
    if(range&&end) rows=rows.filter(row=>row.t>=end-range*1000);
    const origin=Number(node('studio-signal').value), units=origin?'rad/s':'m/s²';
    const magnitudes=rows.map(row=>{
      const values=row.values.slice(origin,origin+3);
      return values.every(Number.isFinite)?Math.hypot(...values):null;
    });
    const enabled=Array.from(document.querySelectorAll('.studio-axis:checked')).map(input=>Number(input.value));
    chart('studio-motion-chart',()=>enabled.map(axis=>({name:(axis===3?'Magnitude':labels[origin+axis])+' '+units,
      points:rows.map((row,index)=>({x:row.t,y:axis===3?magnitudes[index]:row.values[origin+axis]}))})),
      {time:true,axis:'Motion by receive time in '+units});
    if (note().dataset.state !== 'error' || rows.length) {
      clearState(note());
      note().textContent=active ? active+' · '+(active.startsWith('ESP32-SIM-')?'Simulated':'Physical')+
        ' · '+rows.length+' samples' : 'Waiting for telemetry';
    }
    const s=stats(magnitudes);
    const intervals=rows.slice(1).map((row,index)=>(row.t-rows[index].t)/1000).filter(value=>value>0);
    node('studio-motion-stats').textContent=Number.isFinite(s.mean) ?
      'Magnitude min '+fmt(s.min)+' · peak '+fmt(s.max)+' · mean '+fmt(s.mean)+' '+units+
      ' · variance '+fmt(s.variance)+' · mean reception interval '+fmt(stats(intervals).mean)+' s · latest sequence '+(rows.at(-1)?.sequence??'Unavailable')
      : 'Motion measurements unavailable';
    if(page!=='motion') return;
    const chosen=Number(node('studio-distribution').value);
    const values=(chosen===3?magnitudes:rows.map(row=>row.values[origin+chosen])).filter(Number.isFinite);
    const limits=stats(values), bins=Array(12).fill(0);
    const span=limits.max-limits.min||1;
    values.forEach(value=>bins[Math.min(11,Math.floor(12*(value-limits.min)/span))]++);
    chart('studio-histogram',[{name:'Samples by '+units,points:values.length?bins.map((value,i)=>({x:limits.min+(i+.5)*span/12,y:value})):[]}]);
    const rolling=rows.map((row,index)=>stats(magnitudes.slice(Math.max(0,index-9),index+1)));
    for(const [id,key,label] of [['studio-rolling','mean','Trailing 10-sample mean'],['studio-variance','variance','Trailing 10-sample variance']]){
      chart(id,[{name:label,points:rows.map((row,index)=>({x:row.t,y:rolling[index][key]}))}],{time:true});
    }
    chart('studio-jerk',()=>[{name:'m/s³',points:rows.map((row,index)=>{
      const prior=rows[index-1];
      const duration=prior&&(row.uptime-prior.uptime)/1000;
      const current=row.values.slice(0,3), old=prior?.values.slice(0,3);
      const valid=prior&&Number.isInteger(row.uptime)&&Number.isInteger(prior.uptime)&&Number.isInteger(row.sequence)&&
        row.sequence===prior.sequence+1&&duration>0&&[...current,...old].every(Number.isFinite);
      return {x:row.t,y:valid?Math.hypot(...current.map((value,i)=>(value-old[i])/duration)):null};
    })}],{time:true});
    const threshold=Number(node('studio-event-threshold').value);
    const events=rows.filter((row,index)=>!row.values.every(Number.isFinite)||
      (Number.isFinite(magnitudes[index])&&magnitudes[index]>=threshold)).slice(-8).reverse();
    node('studio-events').innerHTML=events.map(row=>'<li>'+safe(new Date(row.t).toLocaleString())+
      ' · sequence '+safe(row.sequence??'Unknown')+' · '+(row.values.every(Number.isFinite)?'Magnitude threshold':'Motion unavailable')+'</li>').join('')
      || '<li>No samples met this rule</li>';
  }
  async function refresh(selectionChanged=false){
    if (pending && !selectionChanged) return;
    const ticket=++version;
    pending=true;
    latestFetch=Date.now();
    duringFetch=[];
    if (selectionChanged) cancelAnimationFrame(animation);
    if (selectionChanged || !records.length) {
      records=[];
      state(note(), 'Loading measurements…', 'loading');
      node('studio-motion-stats').replaceChildren();
      node('studio-events')?.replaceChildren();
      for (const id of plots) if (node(id)) state(node(id), 'Loading measurements…', 'loading');
    }
    try {
      const data=await get('/api/telemetry/history?limit=240'+filter());
      if(ticket!==version)return;
      const history=data.readings.map(convert).reverse();
      const key=record=>JSON.stringify([record.device, record.t, record.sequence]);
      const stored=new Set(history.map(key));
      const live=duringFetch.filter(record=>!stored.has(key(record)));
      records=[...history,...live].sort((a,b)=>a.t-b.t).slice(-240);
      clearState(note());
      draw();
    } catch(error) {
      if(ticket!==version)return;
      fail(note(), 'Stored motion history is unavailable. Live samples can still appear.', error);
      for (const id of plots) {
        const target=node(id);
        if (target?.dataset.state==='loading') state(target, 'Motion history unavailable.', 'error');
      }
    } finally {
      if (ticket===version) {
        pending=false;
        duringFetch=[];
      }
    }
  }
  node('studio-pause').addEventListener('click',()=>{
    paused=!paused;
    node('studio-pause').textContent=paused?'Resume live':'Pause live';
    if(paused)cancelAnimationFrame(animation);
    else refresh();
  });
  node('studio-range').closest('.studio-section').addEventListener('change',draw);
  node('studio-distribution')?.closest('.studio-section').addEventListener('change',draw);
  window.addEventListener('pagehide',()=>cancelAnimationFrame(animation));
  window.addEventListener('pageshow',event=>{if(event.persisted&&!paused)refresh();});
  refresh();
  return {refresh,receive(event){
    if(paused||!event.message||(selected()&&event.message.device_id!==selected()))return;
    const reading=convert(event.message);
    records.push(reading);
    if(records.length>240)records.shift();
    if(Date.now()-latestFetch>15000)refresh();
    if(pending){
      duringFetch.push(reading);
      if(duringFetch.length>240)duringFetch.shift();
    }
    cancelAnimationFrame(animation);
    animation=requestAnimationFrame(draw);
  }};
};
