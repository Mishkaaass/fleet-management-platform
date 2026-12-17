'use strict';
// Display committed audit rows. Replay pacing only controls presentation.
(()=>{
 const $=id=>document.getElementById(id), text=(id,v)=>{$(id).textContent=v;};
 const make=(tag,value,cls)=>{const e=document.createElement(tag);if(value!==undefined)e.textContent=String(value);if(cls)e.className=cls;return e;};
 let lang='en', runId=null, mode='live', index=0, playing=false, timer=null, trace=null, snap=null, sig='', renderedLang=null;
 const labels={title:['Live execution','ביצוע בזמן אמת'],intro:['Follow real controller events as work moves through the system.','עקבו אחר אירועים אמיתיים מהבקר לאורך הביצוע.'],live:['Live','חי'],replay:['Replay','שחזור'],controller:['Controller','בקר'],controllerDesc:['Validates and coordinates','מאמת ומתזמן פעולות'],queue:['Task queue / database','תור משימות / מסד נתונים'],agent:['Agent','סוכן'],agentDesc:['Claims and executes tasks','מקבל ומבצע משימות'],verify:['Verification','אימות'],verifyDesc:['Checks results and health','בודק תוצאות ותקינות'],events:['Controller event stream','יומן אירועי הבקר'],selected:['Selected event','אירוע נבחר'],emptyTitle:['Waiting for an operation','ממתין לפעולה'],emptyDesc:['Run a scenario above. Each persisted event will appear here, including fast events that finish between browser updates.','הפעילו תרחיש למעלה. כאן יופיע כל אירוע שנשמר, גם אם הסתיים בין רענוני המסך.'],raw:['Inspect actual audit record / job result','בדיקת רשומת ביקורת / תוצאת משימה בפועל'],play:['Play','נגן'],pause:['Pause','השהה'],liveNote:['Live updates · actual controller timestamps · logical execution roles','עדכון חי · זמני הבקר בפועל · תפקידי רכיבים'],replayNote:['Replay at reading speed · timestamps unchanged · no tasks rerun','שחזור בקצב קריאה · הזמנים המקוריים נשמרים · אין הרצה מחדש']};
 const tr=(en,he)=>lang==='he'?he:en, L=k=>labels[k][lang==='he'?1:0];
 const descriptions={
 queued:['Job persisted','משימה נשמרה','The controller committed the job and its audit row to the database. It is waiting for an agent.','הבקר שמר את המשימה ואת רשומת הביקורת במסד הנתונים. היא ממתינה לסוכן.','queue'],
 leased:['Agent claimed the job','הסוכן קיבל את המשימה','The authenticated agent obtained a time-limited lease. The controller marked the job running. This is not yet a success result.','הסוכן המזוהה קיבל הרשאת ביצוע מוגבלת בזמן. הבקר סימן את המשימה כפעילה. עדיין אין תוצאת הצלחה.','agent'],
 succeeded:['Result accepted','התוצאה התקבלה','The controller accepted the completion for this job and persisted its result. Inspect the actual reported payload.','הבקר קיבל את דיווח הסיום ושמר את התוצאה. ניתן לבדוק את הנתונים שהתקבלו בפועל.','verify'],
 failed:['Job failed','המשימה נכשלה','The agent reported failure and the controller persisted it. A failed job can be expected during a bad-release drill.','הסוכן דיווח על כשל והבקר שמר אותו. בתרחיש גרסה פגומה זה יכול להיות כשל צפוי.','verify'],
 duplicate_request:['Duplicate recognized','זוהתה בקשה כפולה','The controller found the matching request ID and returned the original job instead of adding another.','הבקר מצא את מזהה הבקשה הקיים והחזיר את המשימה המקורית במקום ליצור משימה נוספת.','controller'],
 monitor_suspect:['First unhealthy observation','תצפית בריאות שלילית ראשונה','The monitor recorded a failed agent health observation. It does not immediately restart the worker.','המנטר תיעד תצפית שלילית מהסוכן. השירות לא מופעל מחדש מיד.','verify'],
 monitor_incident_opened:['Incident opened','נפתחה תקלה','The health policy observed the configured unhealthy streak and opened an incident.','מדיניות הבריאות זיהתה רצף תצפיות שליליות ופתחה תקלה.','controller'],
 monitor_recovery_requested:['Automatic recovery queued','תיקון אוטומטי נכנס לתור','The monitor, not the browser, requested a dedicated recovery job.','המנטר, ולא הדפדפן, יצר משימת תיקון ייעודית.','controller'],
 monitor_verifying:['Recovery verification','אימות ההתאוששות','The monitor entered verification; a restart alone is not proof of recovery.','המנטר עבר לשלב אימות. הפעלה מחדש לבדה אינה הוכחת התאוששות.','verify'],
 monitor_resolved:['Incident resolved','התקלה נפתרה','The configured healthy observations and completed recovery satisfied the monitor policy.','התצפיות התקינות והשלמת משימת התיקון עמדו בתנאי מדיניות הבריאות.','verify'],
 rollout_preflight:['Preflight scheduled','בדיקות מקדימות תוכננו','The controller queued baseline probes for the selected nodes.','הבקר תזמן בדיקות גרסה, תקינות וגיבוב במכונות שנבחרו.','controller'],
 rollout_deploying:['Deployment wave scheduled','תוזמנה קבוצת פריסה','The controller scheduled an activation wave. The recorded node list shows its actual scope.','הבקר תזמן קבוצת הפעלה. רשימת המכונות ברשומה מציגה את היקף הפעולה בפועל.','controller'],
 rollout_rolling_back:['Rollback scheduled','תוזמנה חזרה לגרסה קודמת','The controller stopped expansion and scheduled restoration for touched nodes.','הבקר עצר את התפשטות הפריסה ותזמן שחזור במכונות שהושפעו.','controller'],
 rollout_succeeded:['Rollout verified','הפריסה אומתה','The controller verified every deployment wave.','הבקר אימת את כל קבוצות הפריסה.','verify'],
 rollout_rolled_back:['Rollback verified','השחזור אומת','The controller verified version, health and exact baseline digest for the rollback.','הבקר אימת את הגרסה, התקינות והגיבוב המקורי של השחזור.','verify'],
 rollout_preflight_failed:['Preflight failed','הבדיקות המקדימות נכשלו','The controller stopped before activation.','הבקר עצר לפני הפעלת גרסה.','verify'],
 rollout_rollback_failed:['Rollback not verified','השחזור לא אומת','The controller could not verify the restoration. Inspect the job results.','הבקר לא הצליח לאמת את השחזור. בדקו את תוצאות המשימות.','verify'],
 lease_expired:['Lease expired','הרשאת הביצוע פגה','A running lease expired; controller policy may retry it.','הרשאת ביצוע פגה. המדיניות עשויה לתזמן ניסיון נוסף.','queue'],
 lease_exhausted:['Retry budget exhausted','מוצו ניסיונות הביצוע','The controller reached the bounded retry limit.','הבקר הגיע למגבלת הניסיונות.','verify'],
 queue_timeout:['Queue deadline exceeded','פג זמן ההמתנה בתור','The controller marked the queued rollout task failed.','הבקר סימן את משימת הפריסה הממתינה ככישלון.','verify']};
 const info=e=>descriptions[e.event]||[e.event,e.event,'Committed controller audit event. See the record below.','אירוע שנשמר ביומן הבקר. הרשומה מופיעה להלן.','controller'];
 const list=()=>trace?.events||[];
 const elapsed=e=>Math.max(0,(e.ts-list()[0].ts)*1000);
 function stop(){playing=false;if(timer!==null){clearTimeout(timer);timer=null;}}
 function advance(){if(!playing)return;if(index>=list().length-1){stop();render(true);return;}index++;render(true);timer=setTimeout(advance,800);}
 function replay(i=0){stop();mode='replay';index=Math.max(0,Math.min(i,list().length-1));render(true);}
 function field(root,k,v){if(v===undefined||v===null||v==='')return;const item=make('div',undefined,'event-field');item.append(make('span',k),make('code',v));root.append(item);}
 function render(force=false){const events=list();if(mode==='live')index=Math.max(0,events.length-1);else index=Math.max(0,Math.min(index,events.length-1));const e=events[index];const current=JSON.stringify([lang,runId,mode,index,playing,trace,snap?.counts,snap?.database]);if(!force&&sig===current)return;sig=current;
   if(lang!==renderedLang){for(const n of document.querySelectorAll('[data-t]'))n.textContent=L(n.dataset.t);renderedLang=lang;}
   $('trace-live').setAttribute('aria-pressed',String(mode==='live'));$('trace-replay').setAttribute('aria-pressed',String(mode==='replay'));
   $('trace-replay').disabled=!events.length;$('trace-prev').disabled=!events.length||index===0;$('trace-next').disabled=!events.length||index>=events.length-1;$('trace-play').disabled=!events.length;
   text('trace-play',L(playing?'pause':'play'));text('trace-position',events.length?`${index+1} / ${events.length}`:'—');text('event-count',events.length+' '+tr('events','אירועים'));
   text('trace-note',(mode==='live'?L('liveNote'):L('replayNote'))+(trace?.possible_gap||trace?.capture_error?' · '+tr('Capture may be incomplete','ייתכן שהתיעוד חלקי'):''));
   const c=snap?.counts||{};text('trace-queue',snap?`${tr('Now:','כעת:')} ${c.queued||0} ${tr('queued','ממתינות')} · ${c.running||0} ${tr('running','בביצוע')} · ${snap.database==='postgresql'?'PostgreSQL':'SQLite'}`:'—');
   text('trace-agent',e&&e.node!=='fleet'?e.node:L('agentDesc'));
   for(const n of document.querySelectorAll('[data-component]'))n.dataset.active=String(!!e&&n.dataset.component===info(e)[4]);
   const root=$('event-list');const oldScroll=root.scrollTop;const restoreFocus=root.contains(document.activeElement)?document.activeElement.dataset.event:null;root.replaceChildren();
   if(!events.length)root.append(make('p',tr('No events recorded for this run yet.','עדיין אין אירועים מתועדים להרצה זו.'),'trace-empty'));
   for(const [i,v] of events.entries()){const b=make('button',undefined,'event-row');b.type='button';b.dataset.event=v.id;b.setAttribute('aria-current',String(i===index));const d=info(v);const mark=make('span',undefined,'event-mark');mark.dataset.kind=/failed|suspect|incident_opened|timeout|expired/.test(v.event)?'failure':/succeeded|resolved|rolled_back/.test(v.event)?'success':'neutral';const body=make('span',undefined,'event-body');body.append(make('strong',d[lang==='he'?1:0]),make('small',v.node+(v.event==='queued'?' · '+v.detail:'')));b.append(mark,body,make('span','+'+elapsed(v).toFixed(0)+' ms','event-offset'));b.onclick=()=>replay(i);root.append(b);}
   if(mode==='live')root.scrollTop=root.scrollHeight;else{root.scrollTop=oldScroll;const active=root.querySelector('[aria-current=true]');if(active&&(active.offsetTop<root.scrollTop||active.offsetTop+active.offsetHeight>root.scrollTop+root.clientHeight))root.scrollTop=active.offsetTop;}
   if(restoreFocus){const button=[...root.children].find(n=>n.dataset.event===restoreFocus);button?.focus({preventScroll:true});}
   const fields=$('event-fields');fields.replaceChildren();$('event-raw').hidden=!e;
   if(!e){text('event-title',L('emptyTitle'));text('event-description',L('emptyDesc'));text('event-time','—');text('event-json','');return;}
   const d=info(e);text('event-title',d[lang==='he'?1:0]);text('event-description',d[lang==='he'?3:2]);text('event-time','+'+elapsed(e).toFixed(1)+' ms');const j=trace.jobs?.find(x=>x.id===e.job);const terminal=['succeeded','failed','queue_timeout','lease_exhausted'].includes(e.event);const visibleJob=j?{id:j.id,node:j.node,action:j.action,request_id:j.request_id,...(terminal?{state:j.state,attempt:j.attempt,result:j.result,duration_ms:j.duration_ms}:{})}:null;
   field(fields,tr('Node','מכונה'),e.node);field(fields,tr('Action','פעולה'),j?.action||e.event);field(fields,tr('Job / rollout ID','מזהה משימה / פריסה'),e.job);if(j&&['queued','duplicate_request','succeeded'].includes(e.event))field(fields,tr('Request ID','מזהה בקשה'),j.request_id);if(e.detail)field(fields,tr('Recorded detail','פרט מתועד'),e.detail);if(terminal&&j){field(fields,tr('Execution duration','משך הביצוע'),Number.isFinite(j.duration_ms)?j.duration_ms+' ms':null);field(fields,tr('Reported health','תקינות מדווחת'),typeof j.result?.healthy==='boolean'?String(j.result.healthy):null);field(fields,tr('Reported version','גרסה מדווחת'),j.result?.version);field(fields,'SHA-256',j.result?.sha256);field(fields,'OS',j.result?.os);field(fields,tr('Logical CPUs','מעבדים לוגיים'),j.result?.logical_cpus);}
   text('event-json',JSON.stringify({audit:e,...(visibleJob?{job:visibleJob}:{})},null,2));
 }
 $('trace-live').onclick=()=>{stop();mode='live';render(true);};$('trace-replay').onclick=()=>replay(0);$('trace-prev').onclick=()=>replay(index-1);$('trace-next').onclick=()=>replay(index+1);$('trace-play').onclick=()=>{if(playing){stop();render(true);return;}if(!list().length)return;mode='replay';if(index>=list().length-1)index=0;playing=true;render(true);timer=setTimeout(advance,800);};
 window.FleetTrace={update(r,snapshot,language){lang=language;snap=snapshot;if(runId!==r?.id){stop();mode='live';index=0;runId=r?.id; $('event-raw').open=false;}trace=r?.trace||null;render();}};
 // experience.js begins asynchronous polling before this deferred script loads.
 render(true);
})();
