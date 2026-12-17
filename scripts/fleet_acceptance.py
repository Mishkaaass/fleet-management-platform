#!/usr/bin/env python3
"""Fresh isolated lab: verify every enrolled agent, never an existing host fleet."""
import argparse
import json
from pathlib import Path
import sys
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.lab import Lab, until, rollout_demo


def expected_nodes(lab):
    return {f'node-{i:02}' for i in range(1,lab.nodes+1)}


def healthy_snapshot(snapshot, expected):
    nodes={n['id']:n for n in snapshot['nodes']}
    monitors={m['node']:m for m in snapshot['monitor']}
    return set(nodes)==set(monitors)==expected and all(
        nodes[n]['online'] and monitors[n]['enabled'] and monitors[n]['fresh']
        and monitors[n]['healthy'] is True and monitors[n]['state']=='healthy'
        and monitors[n]['incident_started'] is None for n in expected)


def all_healthy(lab):
    snap=lab.client.call('Snapshot')
    return snap if healthy_snapshot(snap,expected_nodes(lab)) else None


def verify(lab):
    client=lab.client
    nodes=sorted(expected_nodes(lab))
    snap=until(lambda:all_healthy(lab),seconds=30)
    if snap['jobs'] or snap['rollouts']:
        raise RuntimeError('fleet acceptance requires a fresh isolated lab')
    print(f'PASS: {len(nodes)}/{len(nodes)} enrolled, online and freshly service-probed',flush=True)
    evidence={}
    for n in nodes:
        results={}
        for action in ('inventory','disk','demo_health'):
            rid=uuid.uuid4().hex
            jid=lab.submit(n,action,rid)
            assert lab.submit(n,action,rid)==jid
            job=lab.wait_job(jid)
            assert job['node']==n and job['action']==action and job['state']=='succeeded' and job['attempt']==1, (n,action)
            result=job['result']
            if action=='inventory':assert result['os']=='linux' and result['logical_cpus']>0
            if action=='disk':assert result['total_bytes']>0 and 0<=result['available_bytes']<=result['total_bytes']
            if action=='demo_health':assert result['healthy'] is True
            results[action]={'job_id':jid,'verified':True}
        evidence[n]={'read_only_tasks':results}
        print(n+': inventory / disk / explicit health / duplicate IDs PASS',flush=True)
    for n in nodes:
        before=client.call('Snapshot')
        assert healthy_snapshot(before,set(nodes))
        old_ids={j['id'] for j in before['jobs']}
        old_events={e['id'] for e in before['audit']}
        fault=lab.wait_job(lab.submit(n,'demo_fail'))
        assert fault['state']=='succeeded' and fault['result']['stopped'] is True and fault['result']['healthy'] is False
        def resolved():
            s=client.call('Snapshot')
            events=[e for e in s['audit'] if e['id'] not in old_events]
            kinds={e['event'] for e in events if e['node']==n}
            jobs=[j for j in s['jobs'] if j['id'] not in old_ids and j['action']=='demo_recover']
            if not {'monitor_incident_opened','monitor_recovery_requested','monitor_resolved'}<=kinds:return None
            if not healthy_snapshot(s,set(nodes)):return None
            assert not any(e['event']=='auto_recovery_requested' for e in events)
            assert len(jobs)==1 and jobs[0]['node']==n and jobs[0]['state']=='succeeded'
            assert jobs[0]['result']['healthy'] is True and jobs[0]['result']['restarted'] is True
            assert all(e['node']==n for e in events if e['event']=='monitor_incident_opened')
            return s,jobs[0]
        s,recovery=until(resolved,seconds=45)
        m=next(m for m in s['monitor'] if m['node']==n)
        proof=lab.wait_job(lab.submit(n,'demo_health'))
        assert proof['state']=='succeeded' and proof['result']['healthy'] is True
        evidence[n]['recovery']={'fault_job_id':fault['id'],'recovery_job_id':recovery['id'],'health_job_id':proof['id'],'detection_to_resolution_ms':m['last_recovery_ms']}
        print(n+': real service stopped -> monitor incident -> one scoped recovery -> health verified PASS',flush=True)
    n=nodes[-1]
    if lab.postgres:
        lab.compose('stop',n)
    else:
        lab.stop_process(n)
    def offline():
        s=client.call('Snapshot');ns={x['id']:x for x in s['nodes']};ms={x['node']:x for x in s['monitor']}
        return s if not ns[n]['online'] and not ms[n]['fresh'] and ms[n]['healthy'] is None and all(ns[k]['online'] and ms[k]['fresh'] and ms[k]['healthy'] is True for k in nodes if k!=n) else None
    until(offline,seconds=25)
    rid=uuid.uuid4().hex;jid=lab.submit(n,'inventory',rid)
    assert next(j for j in client.call('Snapshot')['jobs'] if j['id']==jid)['state']=='queued'
    if lab.postgres:
        lab.compose('up','-d','--no-deps','--no-build','--pull','never',n)
    else:
        lab.restart_process(n)
    job=lab.wait_job(jid)
    assert job['node']==n and job['state']=='succeeded' and lab.submit(n,'inventory',rid)==jid
    until(lambda:all_healthy(lab),seconds=45)
    print(n+': real offline detection / stale health / queued work / rejoin PASS',flush=True)
    rollout=rollout_demo(lab)
    until(lambda:all_healthy(lab),seconds=45)
    return {'backend':snap['database'],'nodes':len(nodes),'healthy_nodes':len(nodes),'per_node':evidence,'offline_rejoin_verified':n,'all_final_demo_services_healthy':True,'rollout':rollout}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--nodes',type=int,choices=range(2,5),default=4)
    p.add_argument('--docker',action='store_true');p.add_argument('--linux-sudo',action='store_true')
    a=p.parse_args()
    if sys.flags.optimize:p.error('assertions required')
    if a.linux_sudo and not a.docker:p.error('--linux-sudo requires --docker')
    if a.docker:
        from scripts.cluster import Cluster
        lab=Cluster(a.nodes,a.linux_sudo,monitor=True,fleet_monitor=True)
    else:
        lab=Lab(nodes=a.nodes,releases=True,monitor=True,fleet_monitor=True)
    try:
        lab.start()
        evidence=verify(lab)
        if a.docker:
            (lab.state/'fleet-acceptance.json').write_text(json.dumps(evidence,indent=2)+'\n')
        print(json.dumps(evidence,indent=2),flush=True)
        print('FLEET ACCEPTANCE PASS',flush=True)
    finally:
        lab.close()

if __name__=='__main__':main()
