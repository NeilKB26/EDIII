window.fieldlinkLab = ({node,names,labels,fmt,safe,get,section,chart,filter,notice,state,clearState,fail,selected}, page) => {
  if(!['overview','ract','explorer','diagnostics'].includes(page))return null;
  let summaryToken=0,listToken=0,inspectToken=0,cursor=null,rows=[];
  const filters=['session_id','since','until','codec','verified','result'];
  if(page!=='explorer')section('Post-ingest verification','<p>'+notice+
    ' The exact MQTT archive and structured decimal channels are measured separately.</p>'+
    (page==='ract'?'<ol class="studio-flow">'+['Capture','Block','Analyse','Select','Encode','Decode','Verify','Export']
      .map(text=>'<li>'+text+'</li>').join('')+'</ol>':'')+
    (page==='diagnostics'?'<p id="studio-db-health">Checking RACT database…</p>':'')+
    '<div class="studio-summary studio-state" id="studio-summary" data-state="loading">Loading metrics…</div>');
  if(page==='ract'){
    section('Block performance','<label>Metric <select id="studio-block-metric">'+
      [['bytes','Complete packet size'],['archive','MQTT archive size'],['savings','Savings percentage'],['ratio','Compression ratio'],
       ['time','Encode and decode latency'],['samples','Frames per block'],['entropy','Predictability by channel'],['verified','Verification history']]
      .map(([value,label])=>'<option value="'+value+'">'+label+'</option>').join('')+
      '</select></label><div class="studio-plot studio-state" id="studio-block-chart" data-state="loading">Loading blocks…</div><div id="studio-heatmap" class="studio-scroll"></div>');
    node('studio-block-metric').addEventListener('change',analytics);
    section('Synthetic benchmark','<p>Seeded algorithm tests. Timing values are medians across repeated runs.</p>'+
      '<div class="studio-scroll studio-state" id="studio-benchmarks" data-state="loading">Loading benchmark…</div>');
    get('/api/ract/benchmarks').then(data=>{
      const target=node('studio-benchmarks');
      if (!Array.isArray(data)) throw new Error('Expected benchmark rows');
      if (!data.length) {
        state(target, 'No synthetic benchmark results are available.', 'empty');
        return;
      }
      clearState(target);
      target.innerHTML='<table><thead><tr><th>Dataset</th><th>Frames</th><th>Raw packet</th><th>Encoded packet</th>'+
        '<th>Savings</th><th>Median encode</th><th>Verified</th></tr></thead><tbody>'+
        data.map(row=>'<tr><td>'+safe(row.dataset)+'</td><td>'+fmt(row.samples)+'</td><td>'+fmt(row.raw_packet_bytes)+
          ' B</td><td>'+fmt(row.packet_bytes)+' B</td><td>'+fmt(row.savings_percent)+'%</td><td>'+fmt(row.encode_us?.median)+
          ' µs</td><td>'+(row.verified?'Yes':'No')+'</td></tr>').join('')+'</tbody></table>';
    }).catch(error=>fail(node('studio-benchmarks'), 'Synthetic benchmark results are unavailable.', error));
  }
  if(['ract','explorer'].includes(page)){
    section('Inspect and export blocks','<div class="studio-controls"><label>Session <input id="studio-filter-session_id" placeholder="All sessions" size="16" list="studio-sessions"><datalist id="studio-sessions"></datalist></label>'+
      '<label>From <input id="studio-filter-since" type="date"></label><label>To <input id="studio-filter-until" type="date"></label>'+
      '<label>Codec <select id="studio-filter-codec"><option value="">All</option>'+['raw','delta','delta-rle','float64-xor','zlib'].map(x=>'<option>'+x+'</option>').join('')+
      '</select></label><label>Verification <select id="studio-filter-verified"><option value="">All</option><option value="true">Verified</option>'+
      '<option value="false">Rejected</option></select></label><label>Size <select id="studio-filter-result"><option value="">All</option>'+
      '<option value="smaller">Smaller</option><option value="no-savings">No savings</option></select></label>'+
      '<button id="studio-load">Apply filters</button><button id="studio-flush">Finalize partial blocks</button></div>'+
      '<div class="studio-scroll" id="studio-blocks"></div><div class="studio-actions"><button id="studio-older" disabled>Older blocks</button>'+
      '<a href="/api/ract/protocol">Packet specification</a></div><div id="studio-inspection"></div>');
    node('studio-load').addEventListener('click',()=>list());
    node('studio-older').addEventListener('click',()=>list(true));
    node('studio-blocks').addEventListener('click',event=>{
      const block=event.target.closest('[data-block]')?.dataset.block;
      if(block)inspect(block);
    });
    node('studio-flush').addEventListener('click',async()=>{
      const button=node('studio-flush');button.disabled=true;
      try{
        await get('/api/ract/flush',{method:'POST'});
        await new Promise(resolve=>setTimeout(resolve,750));
        refresh();
      }catch(error){fail(node('studio-inspection'), 'Unable to finalize partial blocks. Try again.', error);}
      finally{button.disabled=false;}
    });
  }

  async function summary(){
    const target=node('studio-summary');
    if(!target)return;
    const token=++summaryToken;
    try{
      const data=await get('/api/ract/summary?'+filter().slice(1));
      if(token!==summaryToken)return;
      if (!Number.isInteger(data?.blocks)) throw new Error('Missing RACT block count');
      if(node('studio-db-health'))node('studio-db-health').textContent='RACT database reachable';
      clearState(target);
      const empty=!data.blocks && !data.pending ? '<p class="studio-summary-note studio-state">No RACT blocks or pending frames for this selection.</p>' : '';
      target.innerHTML=empty+[
        ['Verified blocks',fmt(data.verified),fmt(data.pending)+' pending frames · '+fmt(data.failed)+' rejected'],
        ['MQTT archive',fmt(data.archive_encoded)+' B','Raw archive '+fmt(data.archive_raw)+' B'],
        ['Numeric channels',fmt(data.numeric_encoded)+' B','Raw channels '+fmt(data.numeric_raw)+' B'],
        ['Complete packet savings',data.savings_percent==null?'—':fmt(data.savings_percent)+'%',fmt(data.retained_references)+' source references retained']
      ].map(([label,value,info])=>'<article><h3>'+label+'</h3><span class="studio-big">'+value+'</span><p>'+info+'</p></article>').join('');
    }catch(error){if(token===summaryToken){
      fail(target, 'RACT metrics are unavailable. Retrying automatically.', error);
      if(node('studio-db-health'))node('studio-db-health').textContent='RACT database status unavailable';
    }}
  }

  function analytics(){
    const choice=node('studio-block-metric')?.value;
    if(!choice || ['loading','error'].includes(node('studio-blocks').dataset.state))return;
    const items=[...rows].reverse();
    const points=fn=>items.map((row,index)=>({x:index+1,y:fn(row)}));
    const specs={
      bytes:[['Encoded bytes',r=>r.packet_bytes],['Raw bytes',r=>r.raw_packet_bytes]],
      archive:[['Encoded archive bytes',r=>r.archive_bytes?.encoded],['Raw archive bytes',r=>r.archive_bytes?.raw]],
      savings:[['Savings %',r=>r.raw_packet_bytes?100*(1-r.packet_bytes/r.raw_packet_bytes):null]],
      ratio:[['Raw / encoded',r=>r.packet_bytes?r.raw_packet_bytes/r.packet_bytes:null]],
      time:[['Encode ms',r=>r.encode_us==null?null:r.encode_us/1000],['Decode ms',r=>r.decode_us==null?null:r.decode_us/1000]],
      samples:[['Frames',r=>r.sample_count],['Partial (1)',r=>r.partial?1:0]],
      entropy:names.map((name,index)=>[labels[index]+' delta entropy (bits)',row=>row.entropy?.[name]]),
      verified:[['Verified',r=>r.verified],['Rejected',r=>1-r.verified]],
    };
    chart('studio-block-chart',()=>specs[choice].map(([name,fn])=>({name,points:points(fn)})),{axis:'RACT block comparison'});
    const matrix=node('studio-heatmap');
    try {
      clearState(matrix);
      matrix.innerHTML=items.length ? '<h3>Codec selection by block</h3><table><thead><tr><th>Block</th>'+
      labels.map(label=>'<th>'+label+'</th>').join('')+'</tr></thead><tbody>'+
      items.map((row,index)=>'<tr><td>'+String(index+1)+'</td>'+names.map(name=>{
        const codec=row.codecs?.[name]??'—';
        return '<td class="studio-codec" data-codec="'+safe(codec)+'">'+safe(codec)+'</td>';
      }).join('')+'</tr>').join('')+'</tbody></table>' : '';
    } catch (error) {
      fail(matrix, 'Codec selection table is unavailable.', error);
    }
  }

  async function list(older=false){
    const target=node('studio-blocks');
    if(!target)return;
    if(!older)cursor=null;
    ++inspectToken;
    const inspection=node('studio-inspection');
    inspection.replaceChildren();
    clearState(inspection);
    const ticket=++listToken, params=new URLSearchParams({limit:'24'});
    if(selected())params.set('device_id',selected());
    for(const key of filters){
      let value=node('studio-filter-'+key).value;
      if(key==='since'&&value)value+='T00:00:00Z';
      if(key==='until'&&value)value+='T23:59:59.999999Z';
      if(value)params.set(key,value);
    }
    if(cursor)params.set('before_id',cursor);
    state(target, 'Loading blocks…', 'loading');
    node('studio-older').disabled=true;
    const plot=node('studio-block-chart');
    if(plot) state(plot, 'Loading blocks…', 'loading');
    node('studio-heatmap')?.replaceChildren();
    try{
      const data=await get('/api/ract/blocks?'+params);
      if(ticket!==listToken)return;
      if (!Array.isArray(data?.blocks)) throw new Error('Expected a RACT block list');
      rows=data.blocks;
      cursor=data.before_id;
      for(const session of new Set(rows.map(row=>row.session_id))){
        const list=node('studio-sessions');
        if(!Array.from(list.options).some(option=>option.value===session))list.append(new Option(session,session));
      }
      clearState(target);
      target.innerHTML=rows.length?'<table><thead><tr><th>Block</th><th>Device</th><th>Frames</th><th>Packet</th><th>Result</th></tr></thead><tbody>'+
        rows.map(row=>'<tr><td><button data-block="'+safe(row.block_id)+'">'+safe(new Date(row.received_to).toLocaleString())+
          '</button></td><td>'+safe(row.device_id)+' · '+safe(row.provenance||'Unknown')+'</td><td>'+row.sample_count+
          (row.partial?' partial':'')+' · '+fmt(row.motion_frames)+' motion</td><td>'+fmt(row.packet_bytes)+' B</td><td>'+(row.verified?'Verified':'Rejected')+'</td></tr>').join('')+
        '</tbody></table>':'';
      if (!rows.length) state(target, 'No blocks match. Send telemetry or finalize pending frames.', 'empty');
      analytics();
    }catch(error){
      if(ticket!==listToken)return;
      fail(target, 'RACT blocks are unavailable. Apply filters to retry.', error);
      if(plot) state(plot, 'Block chart is unavailable without block data.', 'error');
    }finally{
      if(ticket===listToken)node('studio-older').disabled=!cursor;
    }
  }

  function refresh(){
    summary();
    list();
  }
  refresh();
  const pollSummary=()=>node('studio-summary') ? setInterval(summary,12000) : undefined;
  let timer=pollSummary();
  window.addEventListener('pagehide',()=>clearInterval(timer));
  window.addEventListener('pageshow',event=>{
    if (!event.persisted) return;
    refresh();
    timer=pollSummary();
  });
  return {refresh};

  async function inspect(block){
    const token=++inspectToken,target=node('studio-inspection');
    const base='/api/ract/blocks/'+encodeURIComponent(block);
    state(target, 'Verifying and decoding…', 'loading');
    try{
      const [detail,checked]=await Promise.all([get(base),get(base+'/verify')]);
      if(token!==inspectToken)return;
      const meta=detail.metadata;
      clearState(target);
      target.innerHTML='<h3>'+safe(meta.device_id)+' · '+safe(meta.imu_model??'IMU model unavailable')+
        '</h3><p>Session '+safe(meta.session_id)+' · '+safe(meta.provenance||'Unknown provenance')+
        '</p><p>'+(checked.verified?'Structure verified · Integrity matched · MQTT bytes exact · Decoded available channels exact':
          'Rejected · '+safe(checked.error||'Verification failed'))+'</p>';
      if(!checked.verified)return;
      const url=base+'/export?format=';
      target.innerHTML+='<div class="studio-actions">'+[['csv','CSV'],['json','Decoded JSON'],['jsonl','Original JSONL'],
        ['raw','MQTT frames'],['packet','RACT packet'],['metadata','Metadata']].map(([kind,label])=>
          '<a download href="'+url+kind+'">'+label+'</a>').join('')+'</div>'+
        '<div class="studio-controls"><label>Channel <select id="studio-channel">'+names.map((name,index)=>
          '<option value="'+name+'">'+labels[index]+' · '+safe(meta.units?.[name] ?? 'Unavailable')+'</option>').join('')+
        '</select></label><button id="studio-original">View original MQTT</button></div><div id="studio-channel-detail">Loading decoded data…</div>';
      const info=node('studio-channel-detail');
      const channel=node('studio-channel');
      let decoded, contentToken=0;
      async function draw(){
        const content=++contentToken, name=channel.value;
        try {
          decoded ??= await get(url+'json');
          if(token!==inspectToken || content!==contentToken)return;
          const metric=detail.channel_metrics?.[name];
          const savings=metric?.source_bytes ? fmt(100*(1-metric.encoded_bytes/metric.source_bytes))+'%' : 'Unavailable';
          const entropy=Number.isFinite(metric?.delta_entropy_bits) ? fmt(metric.delta_entropy_bits)+' bits' : 'Unavailable';
          const repetition=Number.isFinite(metric?.repeated_percent) ? fmt(metric.repeated_percent)+'%' : 'Unavailable';
          clearState(info);
          const stats=metric ? '<h3>'+safe(metric.codec ?? 'Unavailable')+' · '+savings+
            '</h3><p>'+safe(metric.reason)+'</p><p>Raw '+fmt(metric.source_bytes)+' B · Encoded '+fmt(metric.encoded_bytes)+
            ' B · Delta entropy '+entropy+' · Repetition '+repetition+
            '</p><div class="studio-plot" id="studio-candidates"></div>' : '<p>Channel statistics are unavailable.</p>';
          info.innerHTML=stats+(decoded.rows.length?'<div class="studio-scroll"><table><thead><tr>'+
          '<th>Received</th><th>Sequence</th><th>Original decimal</th><th>Decoded '+safe(meta.units?.[name] ?? 'Unavailable')+
          '</th><th>Scaled delta</th><th>Ordering</th></tr></thead><tbody>'+decoded.rows.map((row,i)=>'<tr><td>'+safe(row.timestamp)+
          '</td><td>'+safe(row.sequence_number??'—')+'</td><td>'+safe(decoded.original_channels?.[name]?.[i]??'Unavailable')+
          '</td><td>'+safe(row[name]??'Unavailable')+'</td><td>'+safe(i?metric?.scaled_deltas?.[i-1]??'—':'—')+'</td><td>'+safe(row.sequence_state)+'</td></tr>').join('')+
          '</tbody></table></div>':'<p>No decoded rows are available.</p>')+
          (metric?'<details><summary>Delta distribution and statistics</summary><pre>'+
          safe(JSON.stringify({min:metric.min,max:metric.max,mean:metric.mean,variance:metric.variance,
            zero_deltas:metric.zero_deltas,delta_distribution:metric.delta_distribution,rle_run_distribution:metric.rle_run_distribution},null,2))+'</pre></details>':'');
          chart('studio-candidates',()=>Object.entries(metric?.candidates ?? {}).map(([codec,bytes],index)=>
            ({name:codec+' '+bytes+' B',points:[{x:index+1,y:bytes}]})),{axis:'Candidate representation sizes in bytes'});
        } catch(error) {
          if (token===inspectToken && content===contentToken) fail(info, 'Decoded channel data is unavailable.', error);
        }
      }
      channel.addEventListener('change',draw);
      node('studio-original').addEventListener('click',async()=>{
        const content=++contentToken;
        state(info, 'Loading original MQTT frames…', 'loading');
        try{
          const response=await fetch(url+'jsonl', {signal:AbortSignal.timeout(8000)});
          if(!response.ok)throw new Error('Archive request failed with HTTP '+response.status);
          const lines=(await response.text()).trim().split('\n').filter(Boolean).map(line=>JSON.parse(line));
          if(token!==inspectToken || content!==contentToken)return;
          if (!lines.length) {
            state(info, 'No original MQTT frames are available.', 'empty');
            return;
          }
          const box=document.createElement('pre');
          box.textContent=lines.map(row=>new TextDecoder().decode(Uint8Array.from(atob(row.payload_base64),ch=>ch.charCodeAt(0)))).join('\n\n');
          clearState(info);
          info.replaceChildren(box);
        }catch(error){if(token===inspectToken && content===contentToken)fail(info, 'Original MQTT frames are unavailable.', error);}
      });
      draw();
    }catch(error){if(token===inspectToken)fail(target, 'Unable to verify this RACT block. Select it to retry.', error);}
  }
};
