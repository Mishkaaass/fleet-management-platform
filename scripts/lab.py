#!/usr/bin/env python3
"""Fresh loopback-only lab; owns and cleans up only child processes it starts."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import grpc
from fleet.cli import operator
from fleet.dashboard import start_dashboard
from fleet.rpc import Client
from fleet.releases import digest, VERSIONS
from scripts.pki import generate


def until(fn,seconds=12):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        try:
            v=fn()
            if v:return v
        except (grpc.RpcError, FileNotFoundError):pass
        time.sleep(.15)
    raise RuntimeError('timed out waiting for verified state')


def demo_agent_flags(index, monitor=False, fleet_monitor=False):
    """Keep legacy single-worker drills; opt in every lab node for the console."""
    if fleet_monitor and not monitor:
        raise ValueError('fleet monitoring requires explicit monitoring opt-in')
    if index != 0 and not fleet_monitor:
        return []
    return ['--demo-service', '--auto-recover-demo'] + (['--monitor-demo'] if monitor else []) + (['--lab-packages', '--security-lab'] if fleet_monitor else [])


class Lab:
    def __init__(self, postgres=False, nodes=2, releases=False, monitor=False, fleet_monitor=False):
        self.postgres=postgres; self.nodes=nodes; self.releases=releases; self.monitor=monitor; self.children=[];self.logs=[];self.client=None;self.processes={};self.commands={}
        self.fleet_monitor=fleet_monitor
        demo_agent_flags(0, monitor, fleet_monitor)
        self.temp=tempfile.TemporaryDirectory(prefix='fleet-lab-');self.state=Path(self.temp.name)
        self.env=dict(os.environ); self.env.pop('FLEET_DATABASE_URL',None)
        self.env['PYTHONUNBUFFERED']='1'
        self.env.setdefault('GOMAXPROCS','2')
        self.env.setdefault('GOFLAGS','-p=2')
        if postgres:
            if not os.environ.get('FLEET_DATABASE_URL'):
                raise RuntimeError('set FLEET_DATABASE_URL to a dedicated EMPTY lab database')
            self.env['FLEET_DATABASE_URL']=os.environ['FLEET_DATABASE_URL']

    def spawn(self,name,args):
        log=(self.state/(name+'.log')).open('wb');self.logs.append(log)
        child_env = dict(self.env)
        if args[0] != 'fleet.server':
            child_env.pop('FLEET_DATABASE_URL', None)
            child_env.pop('FLEET_DB_PASSWORD', None)
            child_env.pop('FLEET_PG_ADMIN_PASSWORD', None)
        p=subprocess.Popen([sys.executable,'-m',*args],cwd=ROOT,env=child_env,stdin=subprocess.DEVNULL,stdout=log,stderr=log);self.children.append(p);self.processes[name]=p;self.commands[name]=list(args);return p

    def cert(self,name):
        return ['--ca',str(self.state/'ca.crt'),'--cert',str(self.state/(name+'.crt')),'--key',str(self.state/(name+'.key'))]

    def start(self):
        if os.geteuid()==0:raise RuntimeError('run as an ordinary user')
        ids=[f'node-{i:02}' for i in range(1,self.nodes+1)]
        generate(self.state,['fleet-controller','fleet-operator']+['node-'+x for x in ids])
        binary=self.state/'fleet-node'
        subprocess.run(['go','build','-trimpath','-o',str(binary),'./cmd/fleet-node'],cwd=ROOT,check=True,env=self.env)
        catalog=self.state/'catalog'
        if self.releases:
            catalog.mkdir(mode=0o700)
            for v in VERSIONS:
                subprocess.run(['go','build','-trimpath','-ldflags=-X main.releaseVersion='+v,'-o',str(catalog/v),'./cmd/fleet-node'],cwd=ROOT,check=True,env=self.env)
            (catalog/'manifest.json').write_text(json.dumps({v:digest(catalog/v) for v in VERSIONS}))
        self.spawn('controller',['fleet.server',*self.cert('fleet-controller'),'--port-file',str(self.state/'port'),*(['--sqlite',str(self.state/'fleet.sqlite')] if not self.postgres else [])])
        self.client=until(lambda:operator(self.state))
        initial=until(lambda:self.client.call('Snapshot'))
        if initial['nodes'] or initial['jobs'] or initial['audit'] or initial['rollouts']:
            raise RuntimeError('refusing to run a fresh demo against an existing fleet database')
        target='localhost:'+(self.state/'port').read_text()
        for i,n in enumerate(ids):
            self.spawn(n,['fleet.agent','--target',target,*self.cert('node-'+n),'--binary',str(binary),*demo_agent_flags(i,self.monitor,self.fleet_monitor),*(['--release-catalog',str(catalog),'--release-state',str(self.state/(n+'-release'))] if self.releases else [])])
        until(lambda:len([n for n in self.client.call('Snapshot')['nodes'] if n['online']])==self.nodes)
        return self

    def stop_process(self,name):
        p=self.processes[name]
        if p.poll() is not None: raise RuntimeError('lab process already exited')
        p.terminate();p.wait(timeout=8)

    def restart_process(self,name):
        args=list(self.commands[name])
        if name=='controller':
            args+=['--port',(self.state/'port').read_text().strip()]
        return self.spawn(name,args)

    def submit(self,node,action,rid=None):
        return self.client.call('Submit',{'node':node,'action':action,'request_id':rid or uuid.uuid4().hex})['job_id']

    def wait_job(self,jid):
        return until(lambda:next((j for j in self.client.call('Snapshot')['jobs'] if j['id']==jid and j['state'] in ('succeeded','failed')),None))

    def close(self):
        if self.client:self.client.close()
        for p in reversed(self.children):
            if p.poll() is None:p.terminate()
        for p in reversed(self.children):
            try:p.wait(timeout=6)
            except subprocess.TimeoutExpired:p.kill();p.wait(timeout=2)
        for f in self.logs:f.close()
        self.temp.cleanup()

    def diagnostics(self):
        for log in self.state.glob('*.log'):
            print(log.name,':',log.read_text(errors='replace')[-1500:],file=sys.stderr)


def demo(lab):
    c=lab.client
    assert c.call('Snapshot')['database']==('postgresql' if lab.postgres else 'sqlite')
    rid=uuid.uuid4().hex
    j=lab.submit('node-01','inventory',rid)
    assert lab.submit('node-01','inventory',rid)==j
    inventory=lab.wait_job(j); assert inventory['state']=='succeeded' and inventory['result']['os']=='linux'
    disk=lab.wait_job(lab.submit('node-02','disk'));assert disk['state']=='succeeded'
    health=lab.wait_job(lab.submit('node-01','demo_health'));assert health['result']['healthy'] is True
    # Verify certificate role boundary over the real TLS channel.
    node=Client('localhost:'+(lab.state/'port').read_text(),lab.state/'ca.crt',lab.state/'node-node-02.crt',lab.state/'node-node-02.key')
    try:
        try:node.call('Submit',{'node':'node-01','action':'demo_fail','request_id':'denied'})
        except grpc.RpcError as e:assert e.code()==grpc.StatusCode.PERMISSION_DENIED
        else:raise AssertionError('node could submit operator action')
    finally:node.close()
    try:lab.submit('node-02','demo_fail')
    except grpc.RpcError as e:assert e.code()==grpc.StatusCode.FAILED_PRECONDITION
    else:raise AssertionError('disabled demo action accepted')
    t=time.monotonic(); failed=lab.wait_job(lab.submit('node-01','demo_fail'))
    assert failed['state']=='succeeded' and failed['result']['healthy'] is False
    recovery=until(lambda:next((j for j in c.call('Snapshot')['jobs'] if j['action']=='demo_recover' and j['state']=='succeeded'),None))
    elapsed=round((time.monotonic()-t)*1000,2)
    assert recovery['result']['healthy'] is True and recovery['result']['restarted'] is True
    proof=lab.wait_job(lab.submit('node-01','demo_health'));assert proof['result']['healthy'] is True
    data={'database':c.call('Snapshot')['database'],'nodes':lab.nodes,'successful_inventory':True,'idempotent_submission':True,'node_operator_access_denied':True,'disabled_demo_action_denied':True,'real_health_transition':'healthy -> stopped -> healthy','fault_submission_to_verified_recovery_ms':elapsed,'worker_startup_ms':recovery['result']['startup_ms'],'counts':c.call('Snapshot')['counts']}
    print(json.dumps(data,indent=2,sort_keys=True));return data


def rollout_demo(lab):
    nodes=[f'node-{i:02}' for i in range(1,lab.nodes+1)]
    c=lab.client
    def deploy(target):
        data={'nodes':nodes,'target':target,'request_id':uuid.uuid4().hex}
        rid=c.call('StartRollout',data)['rollout_id']
        assert c.call('StartRollout',data)['rollout_id']==rid
        return until(lambda:next((r for r in c.call('Snapshot')['rollouts'] if r['id']==rid and r['ended'] is not None),None),seconds=90)
    good=deploy('v2')
    assert good['state']=='succeeded' and len(good['touched'])==len(nodes)
    assert [len(s['jobs']) for s in good['steps'] if s['phase']=='deploying']==[1]+[min(2,len(nodes)-i) for i in range(1,len(nodes),2)]
    bad=deploy('bad')
    assert bad['state']=='rolled_back' and bad['touched']==nodes[:1]
    assert all(v['version']=='v2' for v in bad['baseline'].values())
    assert bad['steps'][-1]['jobs'][0]['result']==bad['baseline'][nodes[0]]
    # Verify every node again through a subsequent no-op, digest-checked v2 rollout.
    final=deploy('v2')
    assert final['state']=='succeeded' and all(v['version']=='v2' for v in final['baseline'].values())
    result={'database':c.call('Snapshot')['database'],'nodes':len(nodes),'successful_rollout':good['state'],'wave_sizes':[len(s['jobs']) for s in good['steps'] if s['phase']=='deploying'],'healthy_rollout_ms':good['duration_ms'],'bad_rollout':bad['state'],'bad_release_touched':bad['touched'],'bad_rollout_ms':bad['duration_ms'],'rollback_restored_exact_digest':True,'final_all_nodes_v2_healthy':True,'counts':c.call('Snapshot')['counts']}
    print(json.dumps(result,indent=2,sort_keys=True));return result

def restart_demo(lab):
    rollout=rollout_demo(lab)
    c=lab.client
    lab.stop_process('node-01')
    until(lambda:any(n['id']=='node-01' and not n['online'] for n in c.call('Snapshot')['nodes']),seconds=15)
    rid=uuid.uuid4().hex
    job=lab.submit('node-01','inventory',rid)
    assert next(j for j in c.call('Snapshot')['jobs'] if j['id']==job)['state']=='queued'
    lab.stop_process('controller')
    lab.restart_process('controller')
    snap=until(lambda:c.call('Snapshot'),seconds=25)
    assert any(j['id']==job and j['state']=='queued' for j in snap['jobs'])
    assert any(r['state']=='rolled_back' for r in snap['rollouts'])
    assert lab.submit('node-01','inventory',rid)==job
    lab.restart_process('node-01')
    done=lab.wait_job(job);assert done['state']=='succeeded' and done['attempt']==1
    ids=[f'node-{i:02}' for i in range(1,lab.nodes+1)]
    final_id=c.call('StartRollout',{'nodes':ids,'target':'v2','request_id':uuid.uuid4().hex})['rollout_id']
    final=until(lambda:next((r for r in c.call('Snapshot')['rollouts'] if r['id']==final_id and r['ended'] is not None),None),seconds=90)
    assert final['state']=='succeeded' and len(final['baseline'])==lab.nodes and all(v['version']=='v2' and v['healthy'] for v in final['baseline'].values())
    data={'database':c.call('Snapshot')['database'],'nodes':lab.nodes,'controller_process_restarted':True,'agent_process_restarted':True,'offline_detected':True,'queued_job_persisted':True,'idempotency_persisted':True,'all_v2_healthy_after_restart':True,'rollout':rollout}
    print(json.dumps(data,indent=2,sort_keys=True));return data

def main():
    p=argparse.ArgumentParser();p.add_argument('command',choices=['demo','up','rollout-demo','restart-demo','monitor-demo','benchmark','experience']);p.add_argument('--monitor',action='store_true',help='enable bounded health-based remediation of the demo worker');p.add_argument('--releases',action='store_true',help='enable isolated versioned software workers');p.add_argument('--postgres',action='store_true');p.add_argument('--nodes',type=int,default=2);p.add_argument('--dashboard-port',type=int,default=18787);a=p.parse_args()
    if not 2<=a.nodes<=8:p.error('local reference lab supports 2–8 agents')
    lab=Lab(a.postgres,a.nodes,a.releases or a.command in ('rollout-demo','restart-demo','experience'),a.monitor or a.command in ('monitor-demo','experience'),fleet_monitor=a.command=='experience')
    try:
        lab.start()
        if a.command=='demo':demo(lab)
        elif a.command=='rollout-demo':rollout_demo(lab)
        elif a.command=='restart-demo':restart_demo(lab)
        elif a.command=='monitor-demo':
            from scripts.reliability import monitor_demo
            monitor_demo(lab)
        elif a.command=='benchmark':
            from scripts.reliability import benchmark
            benchmark(lab)
        elif a.command=='experience':
            from scripts.experience import serve_experience
            serve_experience(lab,a.dashboard_port)
        else:
            http=start_dashboard(lab.client,a.dashboard_port);thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            print('Dashboard: http://127.0.0.1:'+str(http.server_port),flush=True)
            print('Private state: '+str(lab.state),flush=True)
            print('Operator: python -m fleet.cli --state '+str(lab.state)+' status',flush=True)
            for n in ('node-01','node-02'):lab.submit(n,'inventory')
            try:
                while all(p.poll() is None for p in lab.children):time.sleep(.5)
                raise RuntimeError('lab child exited')
            except KeyboardInterrupt:pass
            finally:http.shutdown();http.server_close();thread.join(timeout=2)
    except Exception:
        lab.diagnostics();raise
    finally:lab.close()

if __name__=='__main__':main()
