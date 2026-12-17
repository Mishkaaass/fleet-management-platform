"""Bounded read-only runbooks executed in the agent, never an arbitrary shell.

No command arguments, environment variables, file paths or PIDs come from RPC.
The process lab shares its host OS; Docker mode observes the container OS.
"""
import os
import json
from pathlib import Path
import subprocess

COMMANDS = {
    'terminal_kernel': 'uname -srmo',
    'terminal_filesystem': 'df -h /',
    'terminal_packages': 'dpkg-query -W (installed package inventory)',
    'terminal_processes': 'fleet processes (agent and managed child only)',
}
TEMPLATES = {
    'system': ('diag_kernel','diag_filesystem','diag_processes'),
    'packages': ('diag_packages',),
    'service': ('demo_health','release_probe','demo_config_probe','diag_processes'),
}
TERMINAL = {k:'diag_'+k.removeprefix('terminal_') for k in COMMANDS}
DIAGNOSTICS = frozenset(TERMINAL.values())


def fixed(argv):
    result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, check=True, timeout=3,
                            env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    return result.stdout.strip()


def process_summary(demo):
    pids = [('agent', os.getpid())]
    if demo and demo.proc and demo.proc.poll() is None:
        pids.append(('demo-service', demo.proc.pid))
    out=[]
    for role,pid in pids:
        try:
            fields = {}
            for line in (Path('/proc')/str(pid)/'status').read_text().splitlines():
                key, _, value = line.partition(':')
                if key in ('Name','State','VmRSS','Threads'):
                    fields[key]=value.strip()
        except FileNotFoundError:
            continue  # the child exited during observation
        out.append({'role':role,'pid':pid,**fields})
    return out


def execute(action, demo=None):
    if action == 'diag_kernel':
        return {'command':'uname -srmo','output':fixed(['/usr/bin/uname','-srmo'])}
    if action == 'diag_filesystem':
        return {'command':'df -h /','output':fixed(['/usr/bin/df','-h','/'])}
    if action == 'diag_processes':
        rows=process_summary(demo)
        return {'command':'fleet processes','output':'ROLE          PID      STATE          RSS          THREADS\n'+'\n'.join(f"{r['role']:13} {r['pid']:<8} {r.get('State','?'):14} {r.get('VmRSS','?'):12} {r.get('Threads','?')}" for r in rows),'processes':rows}
    if action == 'diag_packages':
        # A package database is not available on every Linux distribution.
        if not Path('/usr/bin/dpkg-query').is_file():
            return {'command':'dpkg-query -W','available':False,'output':'No dpkg package database tool is available in this environment.'}
        lines=fixed(['/usr/bin/dpkg-query','-W','-f=${db:Status-Abbrev}\t${binary:Package}\t${Version}\n']).splitlines()
        packages=[]
        for line in lines:
            parts=line.split('\t')
            if len(parts)==3 and len(parts[0])>=2 and parts[0][1]=='i':
                packages.append({'name':parts[1][:160],'version':parts[2][:160]})
        packages.sort(key=lambda p:p['name'])
        sample=packages[:60]
        # The existing Complete RPC permits at most 2048 JSON characters.
        # Leave headroom for protobuf numeric conversion and keep complete rows.
        while True:
            result={'command':'dpkg-query -W','available':True,'total_installed':len(packages),'shown':len(sample),
                    'packages':sample,'output':f'{len(packages)} installed packages; showing {len(sample)} by name (bounded).\n'+'\n'.join(p['name']+'\t'+p['version'] for p in sample)}
            if len(json.dumps(result,allow_nan=False))<=1800:
                return result
            sample.pop()
    raise ValueError('unknown diagnostic action')
