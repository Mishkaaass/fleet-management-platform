#!/usr/bin/env python3
"""Browser acceptance on real local agents. Direct loopback is the release gate.
The explicit relay-only diagnostic mode is not a CSP/origin/navigation test.
Never export the session URL, credentials, or arbitrary lab data.
"""
import argparse
import faulthandler
import json
from pathlib import Path
import sys
import subprocess
import threading
import traceback
import urllib.request
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from playwright.sync_api import sync_playwright, expect
from fleet.dashboard import start_dashboard
from fleet.experience import Experience
from scripts.lab import Lab, until


def security_progress(message):
 # A diagnostic watchdog reports stack locations if a phase becomes silent.
 # It does not grant a pass, abort a job or expose local session URLs.
 faulthandler.cancel_dump_traceback_later()
 print("[security acceptance] "+message,flush=True)
 faulthandler.dump_traceback_later(120,repeat=False)


def verify_browser(lab, *, executable=None, relay=False):
 lab.start()
 from scripts.fleet_acceptance import all_healthy
 until(lambda:all_healthy(lab),seconds=30)
 exp=Experience(lab.client,lab.nodes,docker_shell=hasattr(lab,"compose"),linux_sudo=getattr(lab,"sudo",False))
 server=None
 thread=None
 try:
  if lab.postgres:
   # Verify independent, nonroot access to the actual selected Docker agent.
   cmd=[sys.executable,str(ROOT/'scripts/connect-node.py'),f'node-{lab.nodes:02}']
   if lab.sudo:cmd.append('--linux-sudo')
   observed=subprocess.run(cmd,cwd=ROOT,check=True,text=True,capture_output=True,timeout=30)
   assert 'Local isolated agent:' in observed.stdout and 'uid=' in observed.stdout
   print('Independent local Docker agent diagnostics PASS',flush=True)
  # Reproduce the actual interactive launcher: initial measurements on ALL nodes.
  exp.launch('discovery')
  server=start_dashboard(lab.client,0,exp)
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  base=f'http://127.0.0.1:{server.server_port}'
  print('Real lab connected; browser mode: '+('relay diagnostic' if relay else 'direct loopback'),flush=True)
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=executable,headless=True,args=['--disable-dev-shm-usage'])
   page=browser.new_page(viewport={'width':1440,'height':900},accept_downloads=True)
   errors=[];posts=[]
   page.on('pageerror',lambda e:errors.append(type(e).__name__))
   if relay:
    # Explicit developer diagnostic for environments blocking browser navigation.
    def relay_request(path,opts):
     if not path.startswith('/') or path.startswith('//'):raise ValueError('local paths only')
     headers=dict(opts.get('headers') or {});method=opts.get('method','GET');body=opts.get('body');headers['Origin']=base
     if method=='POST':posts.append(path)
     try:
      with urllib.request.urlopen(urllib.request.Request(base+path,headers=headers,data=body.encode() if body is not None else None,method=method),timeout=5) as resp:
       return {'status':resp.status,'body':resp.read().decode()}
     except urllib.error.HTTPError as e:return {'status':e.code,'body':e.read().decode()}
    page.expose_function('fleetTestRelay',relay_request)
    assets=ROOT/'fleet'
    html=(assets/'experience.html').read_text().replace('<link rel="stylesheet" href="/experience.css">','<style>'+ (assets/'experience.css').read_text()+'</style>').replace('<script defer src="/experience.js"></script>','')
    page.set_content(html)
    page.evaluate("""token=>{location.hash=token;window.fetch=async(path,opts={})=>{const r=await window.fleetTestRelay(path,{method:opts.method||'GET',headers:opts.headers||{},body:opts.body??null});return new Response(r.body,{status:r.status});};}""",exp.token)
    page.add_script_tag(content=(assets/'experience.js').read_text())
   else:
    page.on('request',lambda request:posts.append(request.url.split('#')[0]) if request.method=='POST' else None)
    response=page.goto(base+'/#'+exp.token,wait_until='domcontentloaded',timeout=15000)
    assert response and response.status==200
    assert "frame-ancestors 'none'" in response.headers.get('content-security-policy','')
    assert response.headers.get('cache-control')=='no-store'
    assert page.evaluate("async()=> (await fetch('/experience/state')).status")==403
    assert page.evaluate("async()=> (await fetch('/experience/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({scenario:'inventory'})})).status")==403
   expect(page.locator('#new-operation')).to_be_enabled(timeout=15000)
   assert exp.state()['current']['scenario']=='discovery' and exp.state()['current']['state']=='verified'
   assert len(exp.state()['current']['evidence']['nodes'])==lab.nodes
   # Initial navigation must not submit work or manufacture milestones.
   expect(page.locator('#page-title')).to_have_text('Your first shift')
   expect(page.locator('#guide-content')).to_contain_text('1 / 15 verified workflows')
   expect(page.locator('#guide-start')).to_contain_text('Discover the estate')
   before=len(posts);page.locator('#guide-start').click()
   expect(page.locator('#node-summary h2')).to_have_text(f'node-{lab.nodes:02}')
   expect(page.locator('#guide-context')).to_contain_text('Discovery already verified')
   expect(page.locator('#guide-next')).to_contain_text('Connect and inspect a machine')
   expect(page.locator('#guide-prev')).to_be_disabled()
   page.locator('#guide-next').click()
   expect(page.locator('#terminal-node')).to_have_value(f'node-{lab.nodes:02}')
   expect(page.locator('#terminal-command')).to_have_value('terminal_kernel')
   expect(page.locator('#guide-context')).to_contain_text('Click Run on selected machine')
   assert len(posts)==before and set(exp.state()['milestones'])=={'discover'}
   expect(page.locator('#guide-next')).to_be_disabled()
   expect(page.locator('#guide-prev')).to_be_enabled()
   page.locator('#guide-prev').click()
   expect(page.locator('#guide-context .guide-nav-position')).to_contain_text('Step 1 / 15')
   expect(page.locator('#guide-prev')).to_be_disabled()
   page.locator('#guide-next').click()
   page.locator('#guide-all-steps').click()
   expect(page.locator('#guide-start')).to_contain_text('Connect and inspect a machine')
   expect(page.locator('#guide-home-prev')).to_be_enabled()
   page.locator('#guide-home-restart').click()
   expect(page.locator('#guide-context .guide-nav-position')).to_contain_text('Step 1 / 15')
   page.locator('#guide-all-steps').click();page.locator('#guide-step-security_repair').click()
   expect(page.locator('#guide-context .guide-nav-position')).to_contain_text('Step 15 / 15')
   expect(page.locator('#guide-next')).to_be_disabled()
   page.locator('#guide-prev').click()
   expect(page.locator('#guide-context .guide-nav-position')).to_contain_text('Step 14 / 15')
   page.locator('#guide-restart').click()
   expect(page.locator('#guide-context .guide-nav-position')).to_contain_text('Step 1 / 15')
   assert len(posts)==before and set(exp.state()['milestones'])=={'discover'}
   page.locator('#guide-all-steps').click()
   page.locator('#guide-explore').click();expect(page.locator('#guide-context')).not_to_be_visible()
   print('Guided landing, adjacent navigation, step selection, restart, no new POSTs and free exploration PASS',flush=True)
   assert page.locator('#kpis .kpi').count()==6
   expect(page.locator('#overview-nodes tbody tr')).to_have_count(lab.nodes)
   page.locator('#overview-health-filter').select_option('healthy');expect(page.locator('#overview-nodes tbody tr')).to_have_count(lab.nodes);page.locator('#overview-health-filter').select_option('all')
   page.locator('#overview-search').fill('node-02');expect(page.locator('#overview-nodes tbody tr')).to_have_count(1);expect(page.locator('#overview-nodes tbody')).to_contain_text('node-02');page.locator('#overview-search').fill('')
   page.locator('#overview-health-filter').select_option('offline');expect(page.locator('#overview-nodes tbody')).to_contain_text('No matching records');page.locator('#overview-health-filter').select_option('all')
   search_node=f'node-{lab.nodes:02}';page.locator('#global-search').fill(search_node);expect(page.locator('#overview-nodes tbody tr')).to_have_count(1);page.locator('#global-search').press('Enter');expect(page.locator('#nodes-table tbody')).to_contain_text(search_node);page.locator('#global-search').fill('');page.locator('[data-page="overview"]').click()
   before=len(posts);page.locator('#overview-activity button',has_text='Replay').click();expect(page.locator('#overview-activity .panel-foot')).to_contain_text('Display only');page.locator('#overview-activity button',has_text='Next').click();assert len(posts)==before;page.locator('#overview-activity button',has_text='Live').click()
   print('Overview: actual node counts, search, status filter and read-only replay PASS',flush=True)
   def nav(name):page.locator('[data-page="'+name+'"]').click()
   def run(k,node=None,guided=False):
    previous=exp.state()['current'];previous_id=previous['id'] if previous else None
    page.locator('#new-operation').click();page.locator('#operation-type').select_option(k)
    if node:page.locator('#target-node').select_option(node)
    if k in ('inventory','idempotency'):page.locator('#guided').set_checked(guided)
    expect(page.locator('#launch-operation')).to_be_enabled();page.locator('#launch-operation').click()
    expect(page.locator('#operation-dialog')).not_to_be_visible(timeout=10000)
    if guided:
     expect(page.locator('#continue-run')).to_be_visible(timeout=15000)
     assert exp.state()['current']['gate']==k
     page.locator('#continue-run').click()
    expect(page.locator('#strip-content .badge')).to_have_text('Verified',timeout=20000)
    current=exp.state()['current']
    assert current['id']!=previous_id and current['state']=='verified',current['scenario']
    if k=='idempotency':assert current['evidence']['first_job_id']==current['evidence']['second_job_id']
    if k=='rollback':assert current['evidence']['exact_digest_restored']
    if k in ('recovery','node_recovery'):assert current['evidence']['health']
    if node:assert current['target_node']==node and current['evidence']['node']==node
    if k=='node_recovery':assert all(j['node']==node for j in current['trace']['jobs'])
    expect(page.locator('#new-operation')).to_be_enabled(timeout=10000)
    print(k+': browser -> real HTTP -> mTLS -> agent PASS',flush=True)
   nav('nodes')
   for i in range(1,lab.nodes+1):
    node=f'node-{i:02}'
    page.locator('#nodes-table button',has_text=node).click()
    expect(page.locator('#node-summary h2')).to_have_text(node)
    expect(page.locator('#node-detail')).to_contain_text('linux')
    expect(page.locator('#node-jobs')).to_contain_text('release_probe')
    expect(page.locator('#node-jobs')).to_contain_text('demo_health')
    expect(page.locator('#node-detail')).to_contain_text('Artifact SHA-256');expect(page.locator('#node-detail')).to_contain_text('Live service configuration')
    assert lab.client.call('NodeDetails',{'node':node})['counts']['succeeded']==7
    assert lab.client.call('NodeDetails',{'node':node})['latest']['package']['result']['version']=='absent'
   print(f'Initial discovery: all {lab.nodes} machine views populated from persisted jobs PASS',flush=True)
   # A guide mark is evidence, not click-based completion; console runs exact catalog actions.
   nav('guide');expect(page.locator('#guide-content')).to_contain_text('1 / 15 verified workflows')
   nav('nodes');page.locator('#nodes-table button',has_text=search_node).click()
   page.locator('#node-summary button',has_text='Open terminal').click()
   expect(page.locator('#terminal-node')).to_have_value(search_node)
   if hasattr(lab,'compose'):
    expect(page.locator('#terminal-access')).to_contain_text('scripts/connect-node.py '+search_node)
    expect(page.locator('#terminal-access')).to_contain_text('--shell')
   else:expect(page.locator('#terminal-access')).to_contain_text('only in Docker lab mode')
   nav('guide');page.locator('#guide-start').click()
   expect(page.locator('#guide-context')).to_contain_text('Connect and inspect a machine')
   terminal_ops=('terminal_kernel','terminal_filesystem','terminal_packages','terminal_processes')
   for action in terminal_ops:
    page.locator('#terminal-command').select_option(action)
    previous=exp.state()['current']['id'];page.locator('#terminal-run').click()
    current=until(lambda: (r if (r:=exp.state()['current'])['id']!=previous and r['state']!='running' else None),seconds=30)
    assert current['state']=='verified' and current['target_node']==search_node
    ev=current['evidence'];assert ev['action']=='diag_'+action.removeprefix('terminal_') and ev['result']['output']
    if action=='terminal_packages' and ev['result']['available']:
     assert ev['result']['total_installed']>=ev['result']['shown']>0
    expect(page.locator('#terminal-output .terminal-screen')).to_contain_text(ev['result']['command'],timeout=15000)
    expect(page.locator('#terminal-output')).to_contain_text('View job')
    assert lab.client.call('NodeDetails',{'node':search_node})['latest'][ev['action']]['id']==ev['job_id']
    assert all(j['node']==search_node for j in current['trace']['jobs'])
    expect(page.locator('#terminal-run')).to_be_enabled(timeout=10000)
   expect(page.locator('#guide-context')).to_contain_text('Milestone verified by the controller')
   expect(page.locator('#guide-next')).to_contain_text('Investigate a group at once')
   before=len(posts);marks=exp.state()['milestones'].copy()
   page.locator('#guide-prev').click();expect(page.locator('#guide-context .guide-nav-position')).to_contain_text('Step 1 / 15')
   page.locator('#guide-next').click()
   expect(page.locator('#guide-context')).to_contain_text('Previously verified by the controller')
   expect(page.locator('#guide-next')).to_be_enabled()
   assert len(posts)==before and exp.state()['milestones']==marks
   page.locator('#guide-next').click()
   expect(page.locator('#guide-context')).to_contain_text('System diagnostics and online machines are preselected')
   print('Four catalog console commands returned real scoped, persisted agent output PASS',flush=True)
   selected={'node-02',search_node}
   for template,per_node in (('system',3),('packages',1),('service',4)):
    page.locator('#runbook-template').select_option(template)
    for i in range(1,lab.nodes+1):
     node=f'node-{i:02}';page.locator('#runbook-scope-'+node).set_checked(node in selected)
    previous=exp.state()['current']['id'];page.locator('#runbook-run').click()
    current=until(lambda: (r if (r:=exp.state()['current'])['id']!=previous and r['state']!='running' else None),seconds=45)
    assert current['state']=='verified' and set(current['evidence']['results'])==selected
    assert current['evidence']['jobs_verified']==len(selected)*per_node
    assert all(j['node'] in selected for j in current['trace']['jobs'])
    expect(page.locator('#runbook-outcome')).to_contain_text(str(len(selected)*per_node)+' verified jobs',timeout=15000)
    expect(page.locator('#runbook-run')).to_be_enabled(timeout=10000)
   expect(page.locator('#guide-next')).to_contain_text('Stage a software update')
   nav('guide');expect(page.locator('#guide-content')).to_contain_text('3 / 15 verified workflows')
   expect(page.locator('#guide-start')).to_contain_text('Investigate a group at once')
   expect(page.locator('#guide-home-next')).to_contain_text('Stage a software update')
   expect(page.locator('#guide-home-next')).to_be_enabled()
   page.locator('#guide-explore').click()
   print('Three scoped runbook templates and server-verified guide progression PASS',flush=True)
   nav('nodes')

   page.locator('#nodes-table button',has_text='node-02').click();expect(page.locator('#node-summary h2')).to_have_text('node-02')
   page.locator('#node-summary button',has_text='Collect inventory').click();expect(page.locator('#target-node')).to_have_value('node-02');page.locator('#launch-operation').click();expect(page.locator('#operation-dialog')).not_to_be_visible(timeout=10000);expect(page.locator('#strip-content .badge')).to_have_text('Verified',timeout=15000);assert exp.state()['current']['evidence']['node']=='node-02';print('node-specific inventory: PASS',flush=True)
   nav('nodes');expect(page.locator('#node-detail')).to_contain_text('linux')
   run('node_disk','node-02');run('node_health',search_node);run('node_release',search_node);run('node_inspect',search_node)
   # Scope the deliberate service fault to a node other than node-01.
   run('node_recovery',search_node)
   expect(page.locator('#node-summary h2')).to_have_text(search_node)
   expect(page.locator('#node-run')).to_contain_text('healthy -> stopped -> healthy')
   assert lab.client.call('NodeDetails',{'node':search_node})['latest']['demo_health']['result']['healthy'] is True
   run('inventory',guided=True);run('idempotency',guided=True)
   nav('jobs');expect(page.locator('#job-table')).to_contain_text('inventory')
   run('deploy');nav('rollouts');expect(page.locator('#rollout-waves')).to_contain_text('Canary')
   run('rollback');nav('rollouts');expect(page.locator('#rollout-detail')).to_contain_text('Restored SHA-256')
   nav('audit');page.locator('#trace-source').select_option('current');page.locator('#replay-controls button',has_text='Replay').click();before=len(posts);page.get_by_role('button',name='Play',exact=True).click();page.wait_for_timeout(1800);assert len(posts)==before;page.get_by_role('button',name='Pause',exact=True).click()
   run('recovery');nav('health');expect(page.locator('#health-events')).to_contain_text('Incident resolved')
   # The fleet window has overflowed; per-node data must remain independently accessible.
   snapshot=lab.client.call('Snapshot')
   # The two-node CI variant may not reach 51 jobs naturally. Bounded read-only
   # jobs on the last node deliberately evict the earliest global records.
   for _ in range(max(0,51-int(sum(snapshot['counts'].values())))):
    job=lab.wait_job(lab.submit(search_node,'disk'))
    assert job['state']=='succeeded'
   assert sum(lab.client.call('Snapshot')['counts'].values())>50
   nav('nodes')
   for i in range(1,lab.nodes+1):
    node=f'node-{i:02}'
    page.locator('#nodes-table button',has_text=node).click()
    expect(page.locator('#node-summary h2')).to_have_text(node)
    expect(page.locator('#node-detail')).to_contain_text('linux')
    expect(page.locator('#node-detail')).to_contain_text('Artifact SHA-256');expect(page.locator('#node-detail')).to_contain_text('Live service configuration')
    nd=lab.client.call('NodeDetails',{'node':node})
    assert nd['latest']['inventory']['result']['os']=='linux' and nd['latest']['disk']['result']['total_bytes']>0
    assert nd['latest']['release']['result']['version']=='v2'
   print('After >50 jobs: all nodes still have independently persisted measurements PASS',flush=True)
   # Exercise real approved work orders after all legacy operations have passed.
   def work_order(kind,target,nodes,approve=True,incident=None,delay=0,cancel_start=False):
    nav('workorders')
    page.locator('#mission-kind').select_option(kind)
    if kind=='incident':page.locator('#mission-node').select_option(incident)
    else:
     page.locator('#mission-profile' if kind=='config' else '#mission-package' if kind=='package' else '#mission-release').select_option(target)
     for i in range(1,lab.nodes+1):
      n=f'node-{i:02}'
      page.locator('#mission-scope-'+n).set_checked(n in nodes)
     page.locator('#mission-canary').select_option(nodes[0])
     page.locator('#mission-delay').select_option(str(delay))
    expect(page.locator('#mission-prepare')).to_be_enabled(timeout=10000)
    previous=exp.state()['current']['id'];page.locator('#mission-prepare').click()
    expect(page.locator('#mission-approve')).to_be_visible(timeout=30000)
    current=exp.state()['current'];assert current['id']!=previous and current['review_decision'] is None
    assert all(j['action'] in ('release_probe','demo_health','demo_config_probe','package_probe') for j in current['trace']['jobs'])
    if not approve and kind=='change':
     before=len(posts);nav('guide');expect(page.locator('#guide-resume')).to_be_enabled()
     expect(page.locator('#guide-step-update')).to_be_disabled()
     expect(page.locator('#guide-home-restart')).to_be_disabled()
     expect(page.locator('#guide-home-prev')).to_be_disabled()
     expect(page.locator('#guide-home-next')).to_be_disabled()
     page.locator('#guide-resume').click();expect(page.locator('#mission-approve')).to_be_visible()
     assert len(posts)==before and exp.state()['current']['review_decision'] is None
    page.locator('#mission-approve' if approve else '#mission-reject').click()
    if delay and approve:
     expect(page.get_by_role('button',name='Cancel before start',exact=True)).to_be_visible(timeout=5000)
     pending=exp.state()['current'];assert pending['maintenance_waiting']
     assert all(j['action'] in ('release_probe','demo_health','demo_config_probe','package_probe') for j in pending['trace']['jobs'])
     if cancel_start:page.get_by_role('button',name='Cancel before start',exact=True).click()
    expect(page.locator('#strip-content .badge')).to_have_text('Verified' if approve and not cancel_start else 'Failed',timeout=90000)
    current=exp.state()['current'];assert current['review_decision']==('approved' if approve else 'rejected')
    if approve and not cancel_start:
     assert all(c['verified'] for c in current['evidence']['comparisons'].values())
     assert {n for n,c in current['evidence']['comparisons'].items() if c['in_scope']}==set(nodes if kind!='incident' else [incident])
     expect(page.locator('#mission-results')).to_contain_text('Measured before / after evidence')
    else:
     assert all(j['action'] in ('release_probe','demo_health','demo_config_probe','package_probe') for j in current['trace']['jobs'])
    expect(page.locator('#new-operation')).to_be_enabled(timeout=10000)
    print('Work order '+kind+' '+str(target)+' scope '+','.join(nodes)+' '+('PASS' if approve and not cancel_start else 'REJECTED OR CANCELLED SAFELY'),flush=True)
    return current
   all_nodes=[f'node-{i:02}' for i in range(1,lab.nodes+1)]
   work_order('change','v1',[search_node],approve=False)
   one=work_order('change','v1',[search_node])
   assert one['evidence']['comparisons'][search_node]['after_version']=='v1'
   assert all(c['digest_unchanged'] for n,c in one['evidence']['comparisons'].items() if n!=search_node)
   bulk=work_order('change','v2',all_nodes)
   assert all(c['after_version']=='v2' for c in bulk['evidence']['comparisons'].values())
   config=work_order('config','config_responsive',[search_node])
   assert config['evidence']['comparisons'][search_node]['after_config']['read_timeout_ms']==1000
   assert all(c['before_config']==c['after_config'] for n,c in config['evidence']['comparisons'].items() if n!=search_node)
   # Drift is derived from persisted measured profiles, not a synthetic counter.
   nav('nodes')
   expect(page.locator('#drift-panel .drift-row').nth(1)).to_contain_text('1 different')
   expect(page.locator('#drift-panel .drift-row').nth(1)).to_contain_text(search_node)
   page.locator('#drift-panel .drift-row').nth(1).get_by_role('button',name='Plan correction').click()
   expect(page.locator('#mission-kind')).to_have_value('config')
   expect(page.locator('#mission-profile')).to_have_value('config_standard')
   for n in all_nodes:
    assert page.locator('#mission-scope-'+n).is_checked()==(n==search_node)
   # Recreate the selected worker; verify its independently measured persisted profile.
   if lab.postgres:
    lab.compose('stop',search_node)
    lab.compose('up','-d','--no-deps','--no-build','--pull','never',search_node)
   else:
    lab.stop_process(search_node);lab.restart_process(search_node)
   until(lambda:all_healthy(lab),seconds=45)
   persisted=lab.wait_job(lab.submit(search_node,'demo_config_probe'))
   assert persisted['state']=='succeeded' and persisted['result']['profile']=='responsive'
   assert persisted['result']['sha256']==config['evidence']['comparisons'][search_node]['after_config']['sha256']
   print('Measured drift targets only the differing node; configuration survived agent restart PASS',flush=True)
   restore=work_order('config','config_standard',all_nodes)
   assert all(c['after_config']['profile']=='standard' for c in restore['evidence']['comparisons'].values())
   failed=work_order('change','bad',list(reversed(all_nodes)))
   assert failed['evidence']['outcome']['exact_digest_restored'] and failed['evidence']['outcome']['touched_nodes']==[search_node]
   if lab.nodes>=4:
    incident=work_order('incident',None,[],incident='node-02')
    assert incident['evidence']['outcome']['node']=='node-02'
   installed=work_order('package','package_v1',[search_node])
   assert installed['evidence']['comparisons'][search_node]['after_package']['debian_version']=='1.0-1'
   assert all(c['after_package']['version']=='absent' for n,c in installed['evidence']['comparisons'].items() if n!=search_node)
   # A cancelled maintenance delay must not create package mutations.
   cancelled=work_order('package','package_v2',all_nodes,delay=30,cancel_start=True)
   assert cancelled['maintenance_cancelled'] is True
   updated=work_order('package','package_v2',all_nodes,delay=10)
   assert all(c['after_package']['debian_version']=='2.0-1' for c in updated['evidence']['comparisons'].values())
   broken=work_order('package','package_bad',list(reversed(all_nodes)))
   assert broken['evidence']['outcome']['exact_digest_restored'] and broken['evidence']['outcome']['touched_nodes']==[search_node]
   if lab.postgres:
    lab.compose('stop',search_node);lab.compose('up','-d','--no-deps','--no-build','--pull','never',search_node)
   else:
    lab.stop_process(search_node);lab.restart_process(search_node)
   until(lambda:all_healthy(lab),seconds=45)
   persisted_pkg=lab.wait_job(lab.submit(search_node,'package_probe'))
   assert persisted_pkg['state']=='succeeded' and persisted_pkg['result']==updated['evidence']['comparisons'][search_node]['after_package']
   removed=work_order('package','package_absent',all_nodes)
   assert all(c['after_package']['version']=='absent' for c in removed['evidence']['comparisons'].values())
   security_progress('Package lifecycle complete; checking guide progress (12/15)')
   nav('guide');expect(page.locator('#guide-content')).to_contain_text('12 / 15 verified workflows')
   security_progress('Open security center and inspect the selected agent')
   # Security assessment is based on real file metadata and actual SHA-256.
   nav('security');expect(page.locator('#security-nodes tbody tr')).to_have_count(lab.nodes)
   page.locator('#security-node-'+search_node).click()
   expect(page.locator('#security-nodes')).to_contain_text('Actual policy SHA-256')
   def security_run(button,approve=None):
    decision='audit' if approve is None else ('approve' if approve else 'reject')
    security_progress(button+' / '+decision+': waiting for control to be enabled')
    expect(page.locator(button)).to_be_enabled(timeout=15000)
    previous=exp.state()['current']['id'];page.locator(button).click()
    if approve is not None:
     security_progress(button+' / '+decision+': waiting for measured review')
     expect(page.locator('#security-approve')).to_be_visible(timeout=40000)
     current=exp.state()['current'];assert current['gate']=='security_review'
     assert all(j['action']=='security_audit' for j in current['trace']['jobs'])
     page.locator('#security-approve' if approve else '#security-reject').click()
    security_progress(button+' / '+decision+': waiting for controller result')
    current=until(lambda: (r if (r:=exp.state()['current'])['id']!=previous and r['state']!='running' else None),seconds=65)
    assert current['state']==('failed' if approve is False else 'verified'),current['steps'][-1]
    security_progress(button+' / '+decision+': expected controller result PASS')
    return current
   audit=security_run('#security-audit-all')
   assert len(audit['evidence']['observations'])==lab.nodes
   assert all(e['result']['policy_baseline'] for e in audit['evidence']['observations'].values())
   rejected=security_run('#security-drill',False)
   assert all(j['action']=='security_audit' for j in rejected['trace']['jobs'])
   drill=security_run('#security-drill',True)
   assert drill['evidence']['unselected_unchanged']
   assert set(drill['evidence']['after'][search_node]['result']['findings']) >= {'policy_digest_mismatch','policy_permissions'}
   assert drill['evidence']['after'][search_node]['result']['policy_mode']=='0644'
   assert [j['node'] for j in drill['trace']['jobs'] if j['action']=='security_drill']==[search_node]
   expect(page.locator('#security-nodes')).to_contain_text('Policy content differs from the trusted fixture',timeout=15000)
   # Independent file readback, not merely a second assertion on the same RPC result.
   from fleet.security_lab import NAME, EXPECTED
   import hashlib
   def independent_fixture():
    if hasattr(lab,'compose'):
     # Use the same independently validated local-agent path as the initial
     # diagnostics. No interactive stdin, Compose exec or agent RPC readback.
     cmd=[sys.executable,str(ROOT/'scripts/connect-node.py'),search_node,
          '--project',lab.project,'--security-fixture']
     if lab.sudo:cmd.append('--linux-sudo')
     result=subprocess.run(cmd,cwd=ROOT,stdin=subprocess.DEVNULL,check=True,
                           text=True,capture_output=True,timeout=75)
     measured=json.loads(result.stdout)
     return measured['sha256'],measured['mode']
    path=lab.state/(search_node+'-release')/'security-lab'/NAME
    return hashlib.sha256(path.read_bytes()).hexdigest(),format(path.stat().st_mode&0o777,'04o')
   security_progress("Check changed fixture independently on selected agent")
   actual=independent_fixture()
   assert actual==(drill['evidence']['after'][search_node]['result']['policy_sha256'],'0644')
   security_progress('Restart selected agent and verify deviation persisted')
   if hasattr(lab,'compose'):
    lab.compose('stop',search_node);lab.compose('up','-d','--no-deps','--no-build','--pull','never',search_node)
   else:
    lab.stop_process(search_node);lab.restart_process(search_node)
   until(lambda:all_healthy(lab),seconds=45)
   assert independent_fixture()==actual
   persisted=security_run('#security-audit-'+search_node)
   assert persisted['evidence']['observations'][search_node]['result']==drill['evidence']['after'][search_node]['result']
   repair=security_run('#security-repair',True)
   security_progress('Verify exact restored SHA-256 and permissions independently')
   assert independent_fixture()==(EXPECTED,'0600')
   assert repair['evidence']['unselected_unchanged'] and repair['evidence']['after'][search_node]['result']['policy_baseline']
   assert repair['evidence']['after'][search_node]['result']==audit['evidence']['observations'][search_node]['result']
   expect(page.locator('#security-nodes')).not_to_contain_text('Policy content differs from the trusted fixture',timeout=15000)
   assert lab.client.call('NodeDetails',{'node':search_node})['latest']['security']['result']['policy_mode']=='0600'
   security_progress('Verify completed guide and navigation (15/15)')
   nav('guide');expect(page.locator('#guide-content')).to_contain_text('15 / 15 verified workflows')
   before=len(posts);marks=exp.state()['milestones'].copy()
   page.locator('#guide-home-restart').click()
   expect(page.locator('#guide-context .guide-nav-position')).to_contain_text('Step 1 / 15')
   page.locator('#guide-all-steps').click();expect(page.locator('#guide-content')).to_contain_text('15 / 15 verified workflows')
   page.locator('#guide-step-security_repair').click();expect(page.locator('#guide-next')).to_have_text('Finish tour')
   expect(page.locator('#guide-next')).to_be_enabled();page.locator('#guide-next').click()
   expect(page.locator('#guide-content')).to_contain_text('First shift verified')
   assert len(posts)==before and exp.state()['milestones']==marks
   print('Completed-tour restart, historical evidence, finish, no new POSTs PASS',flush=True)
   print('Fleet security audit, scoped integrity drift, rejection, exact fixture restoration and guide PASS',flush=True)
   print('Debian package install, upgrade, rollback, persistence, remove, maintenance delay and cancellation PASS',flush=True)
   security_progress('All security actions verified; checking responsive layout and RTL')
   for name in ('guide','terminal','runbooks','security'):
    nav(name);page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1');page.set_viewport_size({'width':1440,'height':900})
   nav('workorders');page.set_viewport_size({'width':1366,'height':768});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
   nav('overview');page.set_viewport_size({'width':1366,'height':768});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1');page.set_viewport_size({'width':1440,'height':900})
   page.locator('#language').click();expect(page.locator('html')).to_have_attribute('dir','rtl');page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
   assert not errors,errors;print('All eleven browser operations, four console commands, three runbooks, fifteen walkthrough milestones, approved work orders, rejection, discovery, filters/navigation, replay and RTL: PASS',flush=True);browser.close()
   return {'backend':lab.client.call('Snapshot')['database'],'nodes':lab.nodes,'operations_verified':11,'console_commands_verified':4,'runbook_templates_verified':3,'walkthrough_milestones_verified':15,'guided_landing_verified':True,'guide_adjacent_navigation_verified':True,'guide_restart_preserves_evidence':True,'security_workflows_verified':3,'security_rejection_verified':True,'security_fixture_restart_verified':True,'security_independent_file_readback_verified':True,'package_work_orders_verified':4,'package_restart_persistence_verified':True,'maintenance_delay_verified':True,'maintenance_cancellation_verified':True,'work_orders_verified':9+(lab.nodes>=4),'rejected_work_order_verified':True,'measured_drift_verified':True,'configuration_restart_verified':True,'initial_discovery_verified':True,'targeted_recovery_verified':True,'node_records_survive_global_window':True,'initial_all_nodes_healthy':True,'guided_checkpoints':2,'replay_read_only':True,'rtl_verified':True,'docker_node_diagnostics_verified':bool(lab.postgres),'browser_mode':'relay-diagnostic' if relay else 'direct-loopback'}
 finally:
  faulthandler.cancel_dump_traceback_later()
  print("Closing browser acceptance dashboard and scenario worker",flush=True)
  if server:server.shutdown();server.server_close();thread.join(2)
  exp.close()


def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--docker',action='store_true');p.add_argument('--linux-sudo',action='store_true')
 p.add_argument('--nodes',type=int,choices=range(2,5),default=4)
 p.add_argument('--browser-executable');p.add_argument('--relay-diagnostic',action='store_true')
 a=p.parse_args()
 if a.linux_sudo and not a.docker:p.error('--linux-sudo requires --docker')
 if sys.flags.optimize:p.error('assertions required')
 if a.docker:
  from scripts.cluster import Cluster
  lab=Cluster(a.nodes,a.linux_sudo,monitor=True,exclusive=True,fleet_monitor=True)
 else:lab=Lab(nodes=a.nodes,releases=True,monitor=True,fleet_monitor=True)
 try:
  evidence=verify_browser(lab,executable=a.browser_executable,relay=a.relay_diagnostic)
  if a.docker:
   (lab.state/'browser-acceptance.json').write_text(json.dumps(evidence,indent=2)+'\n')
  print(json.dumps(evidence,indent=2),flush=True)
 except KeyboardInterrupt:
  print('Browser acceptance interrupted; no successful review receipt will be issued.',file=sys.stderr,flush=True)
  raise SystemExit(130) from None
 except Exception as exc:
  # Playwright exception messages may contain the private URL fragment.
  reason=' (browser navigation blocked by administrator policy)' if 'ERR_BLOCKED_BY_ADMINISTRATOR' in str(exc) else ''
  # Report source location only, never the exception message or locals.
  own=[f for f in traceback.extract_tb(exc.__traceback__) if Path(f.filename).resolve()==Path(__file__).resolve()]
  location=(' at verify-browser.py:'+str(own[-1].lineno)) if own else ''
  print('Browser acceptance failed: '+type(exc).__name__+reason+location,file=sys.stderr,flush=True)
  raise SystemExit(1) from None
 finally:
  print("Cleaning only the browser acceptance lab (volumes retained)",flush=True)
  lab.close()

if __name__=='__main__':main()
