#!/usr/bin/env python3
"""Real HTTP-to-mTLS-to-agent acceptance test; no browser mocks or Docker required."""
import argparse
import http.client
import json
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fleet.dashboard import start_dashboard
from fleet.experience import Experience
from scripts.lab import Lab


def verify(lab):
    exp=Experience(lab.client,lab.nodes)
    server=start_dashboard(lab.client,0,experience=exp)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    def request(method,path,body=None,authorized=True):
        conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
        try:
            headers={'Origin':f'http://127.0.0.1:{server.server_port}','Content-Type':'application/json'}
            if authorized:headers['X-Fleet-Session']=exp.token
            conn.request(method,path,json.dumps(body) if body is not None else None,headers)
            r=conn.getresponse();return r.status,r.read()
        finally:conn.close()
    results={}
    try:
        assert request('POST','/experience/run',{'scenario':'inventory'},False)[0]==403
        assert request('POST','/experience/run',{'scenario':'shell'})[0]==400
        assert request('GET','/experience/state',authorized=False)[0]==403
        for name in ('inventory','idempotency','deploy','rollback','recovery'):
            guided=name in ('inventory','idempotency')
            status,raw=request('POST','/experience/run',{'scenario':name,'guided':guided})
            assert status==202,(name,status,raw)
            rid=json.loads(raw)['run_id'];deadline=time.monotonic()+110;continued=False
            while time.monotonic()<deadline:
                status,raw=request('GET','/experience/state');assert status==200
                run=json.loads(raw)['current']
                if run['id']==rid and run.get('gate') and not continued:
                    assert guided
                    checkpoint=run['trace']
                    assert sum(e['event']=='queued' for e in checkpoint['events'])==1,checkpoint
                    assert sum(e['event']=='succeeded' for e in checkpoint['events'])==1,checkpoint
                    assert request('POST','/experience/continue',{'run_id':rid},False)[0]==403
                    assert request('POST','/experience/continue',{'run_id':'wrong'})[0]==409
                    assert request('POST','/experience/continue',{'run_id':rid})[0]==202
                    assert request('POST','/experience/continue',{'run_id':rid})[0]==409
                    continued=True
                if run['id']==rid and run['state']!='running':break
                time.sleep(.2)
            else:raise RuntimeError('scenario timeout: '+name)
            assert run['state']=='verified',run
            assert continued==guided
            trace=run['trace'];events=trace['events'];kinds={e['event'] for e in events}
            assert not trace['possible_gap'] and not trace['capture_error'], trace
            assert len({e['id'] for e in events})==len(events)
            assert {'queued','leased','succeeded'} <= kinds,(name,kinds)
            required={'idempotency':{'duplicate_request'},'deploy':{'rollout_preflight','rollout_deploying','rollout_succeeded'},'rollback':{'failed','rollout_rolling_back','rollout_rolled_back'},'recovery':{'monitor_incident_opened','monitor_recovery_requested','monitor_resolved'}}
            assert required.get(name,set()) <= kinds,(name,kinds)
            assert all(e['job'] in {j['id'] for j in trace['jobs']} for e in events if e['event'] in ('queued','leased','succeeded','failed'))
            results[name]={'state':run['state'],'duration_ms':run['duration_ms'],'evidence':run['evidence'],'trace':trace,'guided_checkpoint_verified':continued,'steps':run['steps']}
            print(name+': VERIFIED',flush=True)
            # Worker finalization may follow its last state write by a tiny interval.
            exp.worker.join(2)
        assert results['idempotency']['evidence']['first_job_id']==results['idempotency']['evidence']['second_job_id']
        assert results['rollback']['evidence']['exact_digest_restored']
        assert results['recovery']['evidence']['health']
        assert request('POST','/experience/run',{'scenario':'recovery'})[0]==409
        targeted={}
        for action in ('inventory','disk'):
            status,raw=request('POST','/experience/task',{'node':'node-02','action':action})
            assert status==202,(status,raw)
            rid=json.loads(raw)['run_id']; deadline=time.monotonic()+30
            while time.monotonic()<deadline:
                status,raw=request('GET','/experience/state');assert status==200
                run=json.loads(raw)['current']
                if run['id']==rid and run['state']!='running':break
                time.sleep(.15)
            else:raise RuntimeError('node task timeout')
            assert run['state']=='verified',run
            assert run['target_node']=='node-02' and run['evidence']['node']=='node-02'
            assert len(run['trace']['jobs'])==1 and run['trace']['jobs'][0]['node']=='node-02'
            assert run['trace']['jobs'][0]['action']==action
            assert {'queued','leased','succeeded'}<={e['event'] for e in run['trace']['events']}
            targeted[action]=run
            exp.worker.join(2)
            print('node-02 '+action+': VERIFIED',flush=True)
        print(json.dumps({'database':lab.client.call('Snapshot')['database'],'scenarios':results,'targeted':targeted},indent=2),flush=True)
    finally:
        server.shutdown();server.server_close();thread.join(2);exp.close()


def main():
    p=argparse.ArgumentParser();p.add_argument('--docker',action='store_true');p.add_argument('--linux-sudo',action='store_true');a=p.parse_args()
    if a.linux_sudo and not a.docker:p.error('--linux-sudo requires --docker')
    if sys.flags.optimize:p.error('assertions required')
    if a.docker:
        from scripts.cluster import Cluster
        lab=Cluster(2,a.linux_sudo,monitor=True,exclusive=True,fleet_monitor=True)
    else:lab=Lab(nodes=2,releases=True,monitor=True,fleet_monitor=True)
    try:lab.start();verify(lab)
    finally:lab.close()

if __name__=='__main__':main()
