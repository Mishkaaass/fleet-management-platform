#!/usr/bin/env python3
"""Inspect or explicitly enter one locally owned, isolated Fleet Docker lab agent.
Never a browser RPC, remote-host connection, privileged exec or root shell.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.cleanup import engine_for, PROJECT, ID
from fleet.security_lab import NAME

NODE = re.compile(r'node-0[1-8]')


def checked_agent(obj, node, uid, gid, root=ROOT):
    cfg, host = obj.get('Config', {}), obj.get('HostConfig', {})
    labels = cfg.get('Labels') or {}
    project = labels.get('com.docker.compose.project', '')
    if not (NODE.fullmatch(node) and PROJECT.fullmatch(project) and
            labels.get('com.docker.compose.service') == node and
            cfg.get('Hostname') == node and cfg.get('Image') == project + ':candidate' and
            cfg.get('User') == f'{uid}:{gid}' and min(uid,gid)>0 and
            ID.fullmatch(obj.get('Id','')) and obj.get('State',{}).get('Running') is True and
            (root/'.lab'/project/'compose.json').is_file()):
        raise RuntimeError('not an active agent belonging to this local Fleet source tree')
    if (host.get('Privileged') or not host.get('ReadonlyRootfs') or
            'ALL' not in (host.get('CapDrop') or []) or host.get('CapAdd') or
            not any(v.startswith('no-new-privileges') for v in (host.get('SecurityOpt') or [])) or
            host.get('PidMode') == 'host' or host.get('NetworkMode') == 'host' or host.get('IpcMode') == 'host'):
        raise RuntimeError('agent isolation checks failed')
    mounts = obj.get('Mounts') or []
    expected_tls = {'/tls/ca.crt','/tls/identity.crt','/tls/identity.key'}
    seen_tls = set()
    state = False
    for mount in mounts:
        dest = mount.get('Destination')
        if dest in expected_tls and mount.get('Type') == 'bind' and mount.get('RW') is False:
            if Path(mount.get('Source','')).parent.resolve() != (root/'.lab'/project).resolve():
                raise RuntimeError('unexpected certificate mount')
            seen_tls.add(dest)
        elif (dest == '/var/lib/fleet' and mount.get('Type') == 'volume' and
              mount.get('Name') == project+'_'+node+'-state'):
            state = True
        elif dest == '/tmp' and mount.get('Type') == 'tmpfs':
            continue
        else:
            raise RuntimeError('unexpected agent mount')
    if not state or seen_tls != expected_tls:
        raise RuntimeError('agent private mounts are incomplete')
    return obj['Id'], project



def read_security_fixture(engine, env, objid, uid, gid):
    """Read only the fixed fixture in an already validated, unprivileged agent.

    Do not attach stdin or a TTY: Compose exec's interactive default is not
    needed for machine-readable output. Bound each engine call and fail closed.
    """
    if not ID.fullmatch(objid) or min(uid,gid) < 1:
        raise ValueError('invalid unprivileged container identity')
    path = '/var/lib/fleet/release/security-lab/' + NAME
    base = engine + ['exec', '--user', f'{uid}:{gid}', objid]
    def capture(*args):
        try:
            return subprocess.run(base+list(args), env=env, stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, check=True, timeout=20).stdout.strip()
        except subprocess.TimeoutExpired:
            raise RuntimeError('noninteractive Docker fixture read timed out: '+args[0]) from None
    checksum = capture('sha256sum', '--', path).split()
    mode = capture('stat', '-c', '%a', '--', path)
    if len(checksum)!=2 or checksum[1]!=path or not re.fullmatch(r'[0-9a-f]{64}', checksum[0]) or not re.fullmatch(r'[0-7]{3,4}',mode):
        raise RuntimeError('unexpected independent fixture output')
    return {'sha256':checksum[0], 'mode':mode.zfill(4)}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('node'); p.add_argument('--linux-sudo', action='store_true')
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--shell',action='store_true',help='explicit opt-in to an unprivileged local container shell')
    mode.add_argument('--security-fixture',action='store_true',help='read only the fixed security exercise file as JSON')
    p.add_argument('--project',help='exact Fleet lab project for fixture verification')
    a=p.parse_args()
    if not NODE.fullmatch(a.node):p.error('choose node-01 through node-08')
    if a.project and not PROJECT.fullmatch(a.project):p.error('exact Fleet project required')
    if a.security_fixture and not a.project:p.error('--security-fixture requires --project')
    engine=engine_for(a.linux_sudo)
    env={k:v for k,v in os.environ.items() if not k.startswith(('COMPOSE_','DOCKER_'))}
    filters=['--filter','label=com.docker.compose.service='+a.node]
    if a.project:filters+=['--filter','label=com.docker.compose.project='+a.project]
    ids=subprocess.check_output(engine+['ps','-q',*filters],env=env,text=True,stdin=subprocess.DEVNULL,timeout=15).split()
    matches=[]
    for objid in ids:
        if not ID.fullmatch(objid):raise RuntimeError('unexpected container ID')
        obj=json.loads(subprocess.check_output(engine+['inspect',objid],env=env,text=True,stdin=subprocess.DEVNULL,timeout=15))[0]
        labels=obj.get('Config',{}).get('Labels') or {}
        project=labels.get('com.docker.compose.project','')
        if not PROJECT.fullmatch(project) or (a.project and project!=a.project) or not (ROOT/'.lab'/project/'compose.json').is_file():continue
        matches.append(checked_agent(obj,a.node,os.getuid(),os.getgid()))
    if len(matches)!=1:raise RuntimeError('start exactly one Fleet Docker lab in this project first')
    objid,project=matches[0]
    if a.security_fixture:
        print(json.dumps(read_security_fixture(engine,env,objid,os.getuid(),os.getgid())),flush=True)
        return
    base=engine+['exec','--user',f'{os.getuid()}:{os.getgid()}']
    print(f'Local isolated agent: {project}/{a.node}; no host or root shell.',flush=True)
    if a.shell:
        print('Manual changes may invalidate the lab. Use Work orders for verified software/configuration changes. Type exit to return.',flush=True)
        subprocess.run(base+['-it',objid,'/bin/sh'],env=env,check=True)
    else:
        for cmd in (['id'],['uname','-srm'],['/opt/fleet/fleet-node','inventory'],['/opt/fleet/fleet-node','disk'],['sha256sum','/var/lib/fleet/release/active']):
            print('$ '+' '.join(cmd),flush=True)
            subprocess.run(base+[objid,*cmd],env=env,check=True)

if __name__=='__main__':main()
