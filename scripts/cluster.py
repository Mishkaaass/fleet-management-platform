#!/usr/bin/env python3
"""Explicit, isolated rootful Docker Compose candidate. No host mounts except per-role TLS and DB init."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import grpc
from fleet.cli import operator
from fleet.dashboard import start_dashboard
from scripts.lab import demo, rollout_demo, until, demo_agent_flags
from scripts.pki import generate


def node_ids(count):
    return [f'node-{i:02}' for i in range(1, count+1)]


POSTGRES_TAG = "postgres:16-alpine3.24"
PROJECT_RE = re.compile(r"fleet-cluster-[a-f0-9]{12}")
POSTGRES_RE = re.compile(r"(?:docker.io/library/)?postgres@sha256:[a-f0-9]{64}")

def resolve_postgres(engine, env):
    # Pull only when the official local tag is missing. Freeze its registry digest.
    cmd = engine + ["image", "inspect", "--format", "{{json .RepoDigests}}", POSTGRES_TAG]
    result = subprocess.run(cmd, env=env, text=True, capture_output=True)
    if result.returncode:
        subprocess.run(engine + ["pull", POSTGRES_TAG], env=env, check=True)
        result = subprocess.run(cmd, env=env, text=True, capture_output=True, check=True)
    return select_postgres_digest(json.loads(result.stdout))

def select_postgres_digest(digests):
    found = {d.removeprefix("docker.io/library/") for d in (digests or []) if POSTGRES_RE.fullmatch(d)}
    if len(found) != 1:
        raise RuntimeError("expected exactly one official PostgreSQL registry digest")
    return found.pop()

def verify_database_runtime(engine, env, image):
    """Inspect the exact local candidate before scanning or starting it."""
    raw = subprocess.check_output(engine+['image','inspect','--format','{{json .}}',image],
                                  env=env,text=True,timeout=30)
    info = json.loads(raw)
    image_id = info.get('Id','')
    layers = info.get('RootFS',{}).get('Layers') or []
    settings = info.get('Config') or {}
    if (not re.fullmatch(r'sha256:[0-9a-f]{64}',image_id) or len(layers)!=1
            or not re.fullmatch(r'sha256:[0-9a-f]{64}',layers[0])):
        raise RuntimeError('database image must contain exactly one clean filesystem layer')
    if (settings.get('Entrypoint')!=['docker-entrypoint.sh'] or settings.get('Cmd')!=['postgres']
            or settings.get('StopSignal')!='SIGINT' or settings.get('User','') not in ('','0','root')
            or 'PGDATA=/var/lib/postgresql/data' not in (settings.get('Env') or [])
            or '/var/lib/postgresql/data' not in (settings.get('Volumes') or {})):
        raise RuntimeError('unexpected PostgreSQL image startup contract')
    # Execute only fixed, read-only checks on the inspected image ID. No
    # published ports, network, host binds, credentials or interactive input.
    check = ('test "$(id -u)" = "$(id -u postgres)" && test "$(id -u)" != 0 '
             '&& test -f /usr/local/bin/gosu && test ! -L /usr/local/bin/gosu '
             '&& test -x /usr/local/bin/gosu '
             '&& cmp -s /usr/local/bin/gosu "$(command -v su-exec)" '
             '&& apk info -e su-exec >/dev/null '
             '&& test -x /usr/local/bin/docker-entrypoint.sh '
             '&& postgres --version')
    result = subprocess.run(engine+['run','--rm','--pull=never','--network','none',
                                    '--read-only','--user','postgres','--cap-drop','ALL',
                                    '--security-opt','no-new-privileges:true','--entrypoint','/bin/sh',
                                    image_id,'-ec',check],env=env,stdin=subprocess.DEVNULL,
                            capture_output=True,text=True,check=True,timeout=60)
    if not re.search(r'PostgreSQL\) 16\.',result.stdout):
        raise RuntimeError('expected PostgreSQL major version 16')
    print('Verified database candidate: one filesystem layer, packaged su-exec bytes, nonroot PostgreSQL 16',flush=True)
    return image_id


def active_fleet_projects(engine, env):
    """Read only: do not stop another session on behalf of a new launcher."""
    names=subprocess.check_output(engine+['ps','--format','{{.Label "com.docker.compose.project"}}'],env=env,text=True)
    return sorted({name for name in names.splitlines() if PROJECT_RE.fullmatch(name)})


def available_memory_mib():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    raise RuntimeError("cannot read available Linux memory")

def require_resources(nodes):
    """Shared read-only resource guard for every cluster entry point."""
    if not 2 <= nodes <= 8:
        raise ValueError('choose 2–8 nodes')
    if shutil.disk_usage(ROOT).free < 8 * 1024**3:
        raise RuntimeError('at least 8 GiB free disk required')
    required = 1536 + nodes * 192
    available = available_memory_mib()
    if available < required:
        raise RuntimeError(f'available memory {available} MiB; need at least {required} MiB for this lab and build')


def config(state, project, count, uid, gid, admin, password, monitor=False, fleet_monitor=False):
    if not re.fullmatch(r'fleet-cluster-[a-f0-9]{12}', project) or not 2 <= count <= 8 or min(uid, gid) < 1:
        raise ValueError('invalid lab scope')
    if not all(re.fullmatch(r'[a-f0-9]{48}', v) for v in (admin, password)) or admin == password:
        raise ValueError('fresh independent credentials required')
    common = dict(image=project+':candidate', user=f'{uid}:{gid}', init=True,
                  read_only=True, cap_drop=['ALL'], security_opt=['no-new-privileges:true'],
                  tmpfs=['/tmp:rw,nosuid,nodev,noexec,size=32m,mode=1777'],
                  pids_limit=96, mem_limit='192m', cpus=0.5, restart='no',
                  logging={'driver':'json-file','options':{'max-size':'5m','max-file':'2'}})
    def certs(ident):
        return [f'{state / (name+ext)}:/tls/{dest}:ro' for name,ext,dest in
                [('ca','.crt','ca.crt'),(ident,'.crt','identity.crt'),(ident,'.key','identity.key')]]
    tls = ['--ca','/tls/ca.crt','--cert','/tls/identity.crt','--key','/tls/identity.key']
    services = {'database': {'image':project+':postgres-candidate',
        'build':{'context':str(ROOT),'dockerfile':'deploy/cluster/Dockerfile','target':'database-runtime','args':{'POSTGRES_BASE':POSTGRES_TAG}},
        'environment':{'POSTGRES_USER':'postgres','POSTGRES_DB':'fleet_lab','POSTGRES_PASSWORD':admin,'FLEET_DB_PASSWORD':password},
        'volumes':['database-data:/var/lib/postgresql/data',f'{ROOT / "deploy/postgres/init.sh"}:/docker-entrypoint-initdb.d/10-fleet.sh:ro'],
        'networks':['database'], 'healthcheck':{'test':['CMD-SHELL',"PGPASSWORD=\"$$FLEET_DB_PASSWORD\" psql -h 127.0.0.1 -U fleet_app -d fleet_lab -tAc 'SELECT 1'"], 'interval':'2s','timeout':'3s','retries':40},
        'mem_limit':'512m','cpus':0.75,'pids_limit':128,'restart':'no','logging':common['logging']}}
    services['controller'] = {**common,'mem_limit':'384m','cpus':1.0,
        'build':{'context':str(ROOT),'dockerfile':'deploy/cluster/Dockerfile','target':'fleet-runtime','args':{'LAB_UID':str(uid),'LAB_GID':str(gid)}},
        'command':['python','-m','fleet.server',*tls,'--port-file','/tmp/port','--port','50051','--container-lab'],
        'environment':{'FLEET_DATABASE_URL':f'postgresql://fleet_app:{password}@database:5432/fleet_lab'},
        'volumes':certs('fleet-controller'),'networks':['agents','database','edge'],
        'ports':[{'target':50051,'host_ip':'127.0.0.1','protocol':'tcp'}],
        'depends_on':{'database':{'condition':'service_healthy'}}}
    volumes = {'database-data':{}}
    for i,n in enumerate(node_ids(count)):
        volume = n+'-state'; volumes[volume] = {}
        services[n] = {**common,'hostname':n,'networks':['agents'],
            'depends_on':{'controller':{'condition':'service_started'}},
            'volumes':certs('node-'+n)+[volume+':/var/lib/fleet'],
            'command':['python','-m','fleet.agent','--target','controller:50051',*tls,'--binary','/opt/fleet/fleet-node',
                       '--release-catalog','/opt/fleet/catalog','--release-state','/var/lib/fleet/release',
                       *demo_agent_flags(i,monitor,fleet_monitor)]}
    return {'name':project,'services':services,'networks':{'agents':{'internal':True},'database':{'internal':True},'edge':{}},'volumes':volumes}


class Cluster:
    def __init__(self, nodes, sudo, monitor=False, scan=False, exclusive=True, fleet_monitor=False):
        if os.geteuid() == 0: raise RuntimeError('run as ordinary user; use --linux-sudo for Docker only')
        if any(os.environ.get(x) for x in ('DOCKER_HOST','DOCKER_CONTEXT','COMPOSE_FILE','COMPOSE_PROJECT_NAME','COMPOSE_ENV_FILES','DOCKER_TLS_VERIFY','DOCKER_CERT_PATH')):
            raise RuntimeError('unset Docker/Compose overrides; only the local rootful engine is supported')
        if not Path('/var/run/docker.sock').is_socket(): raise RuntimeError('local rootful Docker socket unavailable')
        require_resources(nodes)
        self.nodes, self.client, self.sudo = nodes, None, sudo
        self.scan=scan
        if scan and (sudo or not shutil.which("trivy")):
            raise RuntimeError("--scan requires Trivy and direct access to the trusted local Docker engine")
        self.postgres=True
        self.engine = (['sudo','-n'] if sudo else [])+['docker','--host','unix:///var/run/docker.sock']
        self.env = {k:v for k,v in os.environ.items() if not k.startswith(('COMPOSE_','FLEET_','DOCKER_'))}
        self.env['COMPOSE_DISABLE_ENV_FILE']='1'
        self.env['COMPOSE_PARALLEL_LIMIT']='2'
        self.env['BUILDKIT_PROGRESS']='plain'
        if exclusive:
            existing=active_fleet_projects(self.engine,self.env)
            if existing:
                raise RuntimeError('Another Fleet lab is still running: '+', '.join(existing)+'. Stop its original launcher with Ctrl+C before starting a new one. No containers were changed.')
        self.project='fleet-cluster-'+secrets.token_hex(6)
        self.state=ROOT/'.lab'/self.project
        self.state.mkdir(mode=0o700,parents=True,exist_ok=False)
        self.envfile=self.state/'empty.env'; self.envfile.touch(mode=0o600)
        generate(self.state,['fleet-controller','fleet-operator']+['node-'+n for n in node_ids(nodes)],container_lab=True)
        self.file=self.state/'compose.json'
        self.file.write_text(json.dumps(config(self.state,self.project,nodes,os.getuid(),os.getgid(),secrets.token_hex(24),secrets.token_hex(24),monitor,fleet_monitor),indent=2))
        self.file.chmod(0o600)
        self.command=self.engine+['compose','--project-name',self.project,'--project-directory',str(ROOT),'--env-file',str(self.envfile),'-f',str(self.file)]
        self.started=False
        print('Private cluster state:',self.state,flush=True)

    def compose(self,*args,capture=False,merge_stderr=False):
        # Avoid an indefinite Docker CLI wait while retaining the exact project scope.
        timeout = {"build": 600, "up": 240, "pull": 600, "down": 90, "stop": 60}.get(args[0], 60) if args else 60
        # Compose forwards container stderr separately; capture both streams for
        # private diagnostics, but keep machine-readable port/config output clean.
        if merge_stderr:
            if not capture:
                raise ValueError('merged stderr requires capture')
            return subprocess.run(self.command+list(args),env=self.env,check=True,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout).stdout
        return subprocess.run(self.command+list(args),env=self.env,check=True,text=True,capture_output=capture,timeout=timeout).stdout

    def startup_snapshot(self):
        try:
            return self.client.call('Snapshot')
        except grpc.RpcError as exc:
            code=exc.code()
            if code in (grpc.StatusCode.UNAVAILABLE,grpc.StatusCode.DEADLINE_EXCEEDED,grpc.StatusCode.RESOURCE_EXHAUSTED):
                raise
            # A deterministic RPC failure is not an offline node. Fail closed
            # instead of hiding the backend error under a generic 90s timeout.
            raise RuntimeError(f'Controller Snapshot failed: {code.name}; inspect private container-tail.log') from None

    def start(self):
        # Reject rootless or remote daemons; bind mount ownership is intentional.
        security=subprocess.check_output(self.engine+['info','--format','{{json .SecurityOptions}}'],env=self.env,text=True)
        if 'rootless' in security or 'userns' in security: raise RuntimeError('rootful Docker without user namespace remap is required for this candidate')
        pg=resolve_postgres(self.engine,self.env)
        cfg=json.loads(self.file.read_text())
        cfg['services']['database']['build']['args']['POSTGRES_BASE']=pg
        database_image=cfg['services']['database']['image']
        self.file.write_text(json.dumps(cfg,indent=2))
        (self.state/'image-lock.json').write_text(json.dumps({'postgres':pg,'postgres_runtime':database_image},indent=2)+'\n')
        self.compose('config','--quiet')
        # CI must fetch current signed package updates, not reuse a stale APT
        # layer. Build both exact local candidates before scanning either one.
        build_flags=['--no-cache'] if self.scan else []
        self.compose('build',*build_flags,'controller','database')
        verify_database_runtime(self.engine,self.env,database_image)
        if self.scan:
            from scripts.scan import scan_images
            scan_images(self.engine,self.env,self.state,self.project+':candidate',database_image)
        self.started=True
        self.compose('up','-d','--no-build','--pull','never')
        port=self.compose('port','controller','50051',capture=True).strip()
        if not re.fullmatch(r'127\.0\.0\.1:[0-9]+',port): raise RuntimeError('unexpected controller port binding')
        (self.state/'port').write_text(port.split(':')[1])
        self.client=operator(self.state)
        initial=until(self.startup_snapshot,seconds=90)
        if initial['database']!='postgresql': raise RuntimeError('wrong database backend')
        self.wait_online()
        return self

    def wait_online(self):
        expected=set(node_ids(self.nodes))
        observed=set();online=set()
        def ready():
            nonlocal observed,online
            nodes=self.startup_snapshot()['nodes']
            observed={n['id'] for n in nodes}
            online={n['id'] for n in nodes if n['online']}
            return online==expected
        try:
            return until(ready,seconds=90)
        except RuntimeError as exc:
            if str(exc)!='timed out waiting for verified state':
                raise
            raise RuntimeError(f'Fleet not ready: missing={sorted(expected-observed)}, offline={sorted((observed & expected)-online)}, unexpected_online={sorted(online-expected)}; inspect private container-tail.log and container-status.log') from None

    def submit(self,node,action,rid=None):
        return self.client.call('Submit',{'node':node,'action':action,'request_id':rid or uuid.uuid4().hex})['job_id']

    def wait_job(self,jid):
        return until(lambda:next((j for j in self.client.call('Snapshot')['jobs'] if j['id']==jid and j['state'] in ('succeeded','failed')),None),seconds=90)

    def close(self):
        try:
            if self.client: self.client.close()
        finally:
            if self.started:
                # A long interactive session may outlive the initial sudo ticket.
                # Refresh only at cleanup, with an explicit terminal prompt.
                if getattr(self,'sudo',False) and subprocess.run(['sudo','-n','true'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
                    if not sys.stdin.isatty():
                        raise RuntimeError('Docker authorization expired; reauthorize and clean exact project '+self.project)
                    print('Docker authorization required to clean only '+self.project,flush=True)
                    subprocess.run(['sudo','-v'],check=True)
                # Snapshot bounded logs privately before removing containers. Do not
                # print them, or let a log error prevent cleanup.
                try:
                    logs=self.compose('logs','--no-color','--tail','100',capture=True,merge_stderr=True)
                    dest=self.state/'container-tail.log'
                    fd=os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
                    with os.fdopen(fd,'w') as f: f.write(logs)
                except (OSError,subprocess.SubprocessError) as exc:
                    print('Private log capture failed:',type(exc).__name__,file=sys.stderr)
                try:
                    status=self.compose('ps','--all',capture=True,merge_stderr=True)
                    fd=os.open(self.state/'container-status.log',os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
                    with os.fdopen(fd,'w') as f: f.write(status)
                except (OSError,subprocess.SubprocessError) as exc:
                    print('Private status capture failed:',type(exc).__name__,file=sys.stderr)
                # No -v, --rmi or prune. Compose knows this project's exact scope.
                self.compose('down','--timeout','10')
                label='label=com.docker.compose.project='+self.project
                for args in (['ps','-aq'],['network','ls','-q']):
                    left=subprocess.check_output(self.engine+args+['--filter',label],env=self.env,text=True).strip()
                    if left: raise RuntimeError('project cleanup incomplete: '+self.project)
                self.started=False
                print('Removed only',self.project,'containers and networks; retained volumes, images and private evidence.',flush=True)


def verify(cluster):
    recovery=demo(cluster)
    rollout=rollout_demo(cluster)
    c=cluster.client
    node='node-01'
    cluster.compose('stop','--timeout','10',node)
    until(lambda:any(n['id']==node and not n['online'] for n in c.call('Snapshot')['nodes']),seconds=30)
    rid=uuid.uuid4().hex
    job=cluster.submit(node,'inventory',rid)
    assert next(j for j in c.call('Snapshot')['jobs'] if j['id']==job)['state']=='queued'
    cluster.compose('stop','--timeout','10','controller','database')
    cluster.compose('up','-d','--no-build','controller')
    new_port=cluster.compose('port','controller','50051',capture=True).strip()
    if not re.fullmatch(r'127\.0\.0\.1:[0-9]+',new_port): raise RuntimeError('unexpected restart port')
    (cluster.state/'port').write_text(new_port.split(':')[1]); c.close(); cluster.client=c=operator(cluster.state)
    snapshot=until(lambda:c.call('Snapshot'),seconds=90)
    assert any(j['id']==job and j['state']=='queued' for j in snapshot['jobs'])
    assert any(r['state']=='rolled_back' for r in snapshot['rollouts'])
    assert cluster.submit(node,'inventory',rid)==job
    cluster.compose('up','-d','--no-build','--force-recreate','--no-deps',node)
    cluster.wait_online()
    done=cluster.wait_job(job); assert done['state']=='succeeded' and done['attempt']==1
    final_id=c.call('StartRollout',{'nodes':node_ids(cluster.nodes),'target':'v2','request_id':uuid.uuid4().hex})['rollout_id']
    final=until(lambda:next((r for r in c.call('Snapshot')['rollouts'] if r['id']==final_id and r['ended'] is not None),None),seconds=90)
    assert final['state']=='succeeded' and len(final['baseline'])==cluster.nodes and all(v['version']=='v2' and v['healthy'] for v in final['baseline'].values())
    evidence={'database':'postgresql','nodes':cluster.nodes,'offline_detected':True,'queued_job_survived_controller_and_database_restart':True,'idempotency_survived':True,'agent_recreated_with_same_v2':True,'all_versions_verified':True,'recovery':recovery,'rollout':rollout}
    (cluster.state/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
    print(json.dumps(evidence,indent=2),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['demo','up','monitor-demo','benchmark','experience']);p.add_argument('--monitor',action='store_true');p.add_argument('--scan',action='store_true',help='require image vulnerability scans before starting (CI)');p.add_argument('--nodes',type=int,default=2);p.add_argument('--linux-sudo',action='store_true');p.add_argument('--dashboard-port',type=int,default=18788);a=p.parse_args()
    if not 2<=a.nodes<=8:p.error('choose 2–8 nodes')
    if not 1024<=a.dashboard_port<=65535:p.error('choose an unprivileged dashboard port')
    if sys.flags.optimize:p.error('run with assertions enabled')
    try:
        cluster=Cluster(a.nodes,a.linux_sudo,a.monitor or a.command in ('monitor-demo','experience'),a.scan,exclusive=True,fleet_monitor=a.command=='experience')
    except RuntimeError as exc:
        p.error(str(exc))
    try:
        cluster.start()
        if a.command=='demo': verify(cluster)
        elif a.command=='monitor-demo':
            from scripts.reliability import monitor_demo
            evidence=monitor_demo(cluster)
            (cluster.state/'monitor-evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
        elif a.command=='benchmark':
            from scripts.reliability import benchmark
            evidence=benchmark(cluster)
            (cluster.state/'benchmark-evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
        elif a.command=='experience':
            from scripts.experience import serve_experience
            serve_experience(cluster,a.dashboard_port)
        else:
            http=start_dashboard(cluster.client,a.dashboard_port)
            t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
            print(f'Dashboard: http://127.0.0.1:{http.server_port}',flush=True)
            print(f'Operator: python -m fleet.cli --state {cluster.state} status',flush=True)
            for n in node_ids(a.nodes):cluster.submit(n,'inventory')
            try:
                while True:time.sleep(1)
            finally:http.shutdown();http.server_close();t.join(timeout=2)
    except KeyboardInterrupt:pass
    finally:cluster.close()

if __name__=='__main__':main()
