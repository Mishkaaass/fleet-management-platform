'use strict';
const el=id=>document.getElementById(id);
const text=(tag,v,cls)=>{const x=document.createElement(tag);x.textContent=String(v??'—');if(cls)x.className=cls;return x;};
const row=(parent,values)=>{const r=document.createElement('tr');for(const [value,cls] of values)r.append(text('td',value,cls));parent.append(r);};
const time=v=>v?new Date(v*1000).toLocaleTimeString():'—';
async function refresh(){
 try{const r=await fetch('/snapshot',{cache:'no-store'});if(!r.ok)throw Error('unavailable');const s=await r.json();el('connection').textContent='LIVE / gRPC';el('db').textContent=s.database.toUpperCase();document.dispatchEvent(new CustomEvent('fleet:snapshot',{detail:s}));
 const mon=s.monitor||[];
 const counts=s.counts||{};el('metrics').replaceChildren();for(const [name,n] of [['Online nodes',s.nodes.filter(n=>n.online).length],['Queued',counts.queued||0],['Running',counts.running||0],['Succeeded',counts.succeeded||0],['Failed',counts.failed||0],['Open incidents',mon.filter(m=>m.enabled&&m.incident_started!=null).length]]){const c=document.createElement('div');c.className='metric';c.append(text('p',name),text('strong',n));el('metrics').append(c);}
 el('nodes').replaceChildren();for(const n of s.nodes)row(el('nodes'),[[n.id],[n.online?'Online':'Offline',n.online?'ok':'fail'],[n.deployment?'Enabled':'Disabled'],[n.demo?'Enabled':'Disabled'],[n.auto_recover?'Enabled':'Disabled'],[time(n.last_seen)]]);
 el('monitors').replaceChildren();
 for(const m of mon)row(el('monitors'),[[m.node],[m.healthy===null?'Unknown':m.healthy?'Healthy':'Unhealthy',m.healthy===null?'queued':m.healthy?'ok':'fail'],[m.state.replaceAll('_',' '),m.state==='healthy'?'ok':['needs_attention','rate_limited'].includes(m.state)?'fail':'queued'],[m.incident_started==null?'—':time(m.incident_started)],[m.attempts],[m.last_recovery_ms==null?'—':m.last_recovery_ms+' ms']]);
 if(!mon.length)row(el('monitors'),[['No opted-in demo monitors']]);
 el('rollouts').replaceChildren();
 for(const r of (s.rollouts||[])){
   const d=document.createElement('article');d.className='rollout';
   const state=r.state;const cls=state==='succeeded'||state==='rolled_back'?'ok':state.endsWith('failed')?'fail':'queued';
   d.append(text('h3',r.target.toUpperCase()+' · '+state.replaceAll('_',' '),cls),text('p',r.nodes.length+' selected · '+r.touched.length+' scheduled for activation · '+(r.duration_ms==null?'in progress':r.duration_ms+' ms')));
   for(const step of r.steps){const line=document.createElement('div');line.className='wave';line.append(text('strong',step.phase.replaceAll('_',' ')));for(const j of step.jobs)line.append(text('span',j.node+' · '+(j.result.version||'—')+' · '+(j.verified?'verified':'failed'),j.verified?'ok':'fail'));d.append(line);}
   if(r.current.length){const line=document.createElement('div');line.className='wave';line.append(text('strong','Current wave'));for(const j of r.current)line.append(text('span',j.node+' · '+j.action,'queued'));d.append(line);}
   el('rollouts').append(d);
 }
 if(!(s.rollouts||[]).length)el('rollouts').append(text('p','No rollout yet. Start one from the authenticated operator interface.'));
 el('jobs').replaceChildren();for(const j of s.jobs)row(el('jobs'),[[j.node],[j.action],[j.state,j.state==='succeeded'?'ok':j.state==='failed'?'fail':'queued'],[j.attempt],[j.duration_ms==null?'—':j.duration_ms+' ms'],[j.result?JSON.stringify(j.result):'—']]);
 el('audit').replaceChildren();for(const e of s.audit){const d=document.createElement('div');d.className='event';d.append(text('span',time(e.ts)),text('span',e.node+' · '+e.event+(e.detail?' · '+e.detail:'')));el('audit').append(d);}
 }catch(e){el('connection').textContent='OFFLINE / stale data';document.dispatchEvent(new CustomEvent('fleet:snapshot',{detail:null}));}finally{setTimeout(refresh,1200);}
}refresh();
