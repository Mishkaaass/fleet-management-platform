"""Bounded local verification; imports shared helpers lazily to avoid cycles."""
import json
import http.client
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from fleet.metrics import percentile, exposition


def monitor_demo(lab):
    from scripts.lab import until
    c=lab.client
    def snapshot():
        return c.call('Snapshot')
    def monitor():
        return next((m for m in snapshot()['monitor'] if m['node']=='node-01'), None)
    until(lambda: (m:=monitor()) and m['fresh'] and m['healthy'])
    start=time.monotonic()
    fault=lab.wait_job(lab.submit('node-01','demo_fail'))
    assert fault['state']=='succeeded' and fault['result']['healthy'] is False
    def resolved():
        s=snapshot()
        events={e['event'] for e in s['audit']}
        m=next((m for m in s['monitor'] if m['node']=='node-01'),None)
        return s if m and m['state']=='healthy' and m['last_recovery_ms'] is not None and {'monitor_incident_opened','monitor_recovery_requested','monitor_resolved'}<=events else None
    final=until(resolved,seconds=45)
    elapsed=round((time.monotonic()-start)*1000,2)
    events=[e for e in final['audit'] if e['node']=='node-01']
    assert not any(e['event']=='auto_recovery_requested' for e in events)
    recoveries=[j for j in final['jobs'] if j['action']=='demo_recover']
    assert len(recoveries)==1 and recoveries[0]['state']=='succeeded' and recoveries[0]['result']['healthy'] is True
    assert recoveries[0]['result']['restarted'] is True
    m=next(m for m in final['monitor'] if m['node']=='node-01')
    # An independent explicit health request confirms the monitored service.
    proof=lab.wait_job(lab.submit('node-01','demo_health'))
    assert proof['result']['healthy'] is True
    assert b'fleet_demo_incidents_open 0\n' in exposition(snapshot())
    from fleet.dashboard import start_dashboard
    http_server=start_dashboard(c,0)
    thread=threading.Thread(target=http_server.serve_forever,daemon=True);thread.start()
    conn=http.client.HTTPConnection('127.0.0.1',http_server.server_port,timeout=4)
    try:
        conn.request('GET','/metrics')
        response=conn.getresponse()
        assert response.status==200 and b'fleet_demo_incidents_open 0\n' in response.read()
    finally:
        conn.close();http_server.shutdown();http_server.server_close();thread.join(timeout=2)
    result={'database':final['database'],'nodes':lab.nodes,'real_health_transition':'healthy -> stopped -> healthy',
            'health_based_policy_verified':True,'legacy_completion_trigger_used':False,
            'automatic_recovery_jobs':len(recoveries),'detection_to_resolution_ms':m['last_recovery_ms'],
            'fault_submission_to_observed_resolution_ms':elapsed,'final_health_probe':True,'live_metrics_http_verified':True}
    print(json.dumps(result,indent=2,sort_keys=True),flush=True)
    return result


def benchmark(lab):
    """Fresh lab only; 3 inventory/disk requests per node, no destructive load."""
    from scripts.lab import until
    c=lab.client
    before=c.call('Snapshot')
    if before['jobs'] or before['rollouts']:
        raise RuntimeError('benchmark requires a fresh idle lab')
    requests=[(f'node-{i:02}',action) for i in range(1,lab.nodes+1) for action in ('inventory','disk','inventory')]
    start=time.monotonic()
    with ThreadPoolExecutor(max_workers=4) as pool:
        ids=list(pool.map(lambda x:lab.submit(*x),requests))
    submitted=time.monotonic()
    def finished():
        jobs=[j for j in c.call('Snapshot')['jobs'] if j['id'] in ids]
        return jobs if len(jobs)==len(ids) and all(j['state'] in ('succeeded','failed') for j in jobs) else None
    jobs=until(finished,seconds=90)
    elapsed=time.monotonic()-start
    assert len(set(ids))==len(requests) and all(j['state']=='succeeded' for j in jobs)
    durations=[j['duration_ms'] for j in jobs]
    queue=[max(0,(j['started']-j['created'])*1000) for j in jobs]
    end_to_end=[max(0,(j['ended']-j['created'])*1000) for j in jobs]
    result={'database':before['database'],'nodes':lab.nodes,'jobs':len(jobs),'submission_workers':4,'successful_jobs':len(jobs),
            'submission_ms':round((submitted-start)*1000,2),'wall_ms':round(elapsed*1000,2),
            'observed_jobs_per_second':round(len(jobs)/elapsed,2),
            'job_execution_p50_ms':percentile(durations,.5),'job_execution_p95_ms':percentile(durations,.95),
            'queue_wait_p95_ms':round(percentile(queue,.95),2),'server_end_to_end_p95_ms':round(percentile(end_to_end,.95),2),
            'scope':'single fresh lab, 3 read-only jobs per node, one run, not capacity or SLO certification'}
    print(json.dumps(result,indent=2,sort_keys=True),flush=True)
    return result
