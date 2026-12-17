#!/usr/bin/env python3
"""Remove only stopped containers and networks of an exact old fleet lab.

No force, volume removal, image removal, pruning, or arbitrary Compose file.
"""
import argparse
import os
from pathlib import Path
import re
import subprocess

PROJECT = re.compile(r'fleet-cluster-[0-9a-f]{12}')
ID = re.compile(r'[0-9a-f]{12,64}')


def engine_for(sudo):
    if os.geteuid() == 0:
        raise RuntimeError('run as ordinary user; --linux-sudo is for Docker only')
    if any(os.environ.get(k) for k in ('DOCKER_HOST', 'DOCKER_CONTEXT', 'DOCKER_TLS_VERIFY', 'DOCKER_CERT_PATH', 'COMPOSE_FILE', 'COMPOSE_PROJECT_NAME')):
        raise RuntimeError('unset Docker/Compose overrides first')
    if not Path('/var/run/docker.sock').is_socket():
        raise RuntimeError('local rootful Docker socket unavailable')
    return (['sudo','-n'] if sudo else []) + ['docker','--host','unix:///var/run/docker.sock']


def cleanup(engine, project, apply=False):
    if not PROJECT.fullmatch(project):
        raise ValueError('exact fleet-cluster project ID required')
    label='label=com.docker.compose.project='+project
    env={k:v for k,v in os.environ.items() if not k.startswith(('COMPOSE_', 'DOCKER_'))}
    def query(args):
        values=subprocess.check_output(engine+args+['--filter',label],env=env,text=True).split()
        if not all(ID.fullmatch(v) for v in values):
            raise RuntimeError('unexpected Docker object identifier')
        return values
    running=query(['ps','-q'])
    if running:
        raise RuntimeError('refusing cleanup: project still has running containers; stop it normally first')
    containers=query(['ps','-aq']); networks=query(['network','ls','-q'])
    print(f'{project}: {len(containers)} stopped containers, {len(networks)} networks; volumes and images retained')
    if not apply:
        return
    if query(['ps','-q']):
        raise RuntimeError('project became active; refusing cleanup')
    # Docker refuses running-container removal without --force and refuses
    # removal of networks with active endpoints. No volume flag is used.
    for obj in containers:
        subprocess.run(engine+['rm',obj],env=env,check=True)
    for obj in networks:
        subprocess.run(engine+['network','rm',obj],env=env,check=True)
    if query(['ps','-aq']) or query(['network','ls','-q']):
        raise RuntimeError('cleanup incomplete; review the exact project')
    print('Verified: no remaining containers or networks for this project.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('project');p.add_argument('--apply',action='store_true');p.add_argument('--linux-sudo',action='store_true')
    a=p.parse_args();cleanup(engine_for(a.linux_sudo),a.project,a.apply)

if __name__=='__main__':main()
