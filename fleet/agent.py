"""Unprivileged agent. No shell, host package changes, arbitrary process or path RPC."""
import argparse
import contextlib
import http.client
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import time
import grpc
from .rpc import Client
from . import diagnostics
from .packages import LabPackages
from .security_lab import SecurityLab, ACTIONS as SECURITY_ACTIONS


class UnixHTTP(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__('localhost', timeout=0.5)
        self.path = str(path)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


class DemoWorker:
    def __init__(self, binary):
        self.binary = str(binary)
        self.temp = tempfile.TemporaryDirectory(prefix='fleet-worker-')
        self.socket = Path(self.temp.name) / 'health.sock'
        self.proc = None
        self.profile = "standard"

    def healthy(self):
        if self.proc is None or self.proc.poll() is not None:
            return False
        conn = UnixHTTP(self.socket)
        try:
            conn.request('GET', '/health')
            response = conn.getresponse()
            return response.status == 200 and json.loads(response.read(256)) == {'status': 'healthy'}
        except (OSError, ValueError, http.client.HTTPException):
            return False
        finally:
            conn.close()

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=1)
        self.socket.unlink(missing_ok=True)

    def recover(self):
        if self.healthy():
            return {'healthy': True, 'restarted': False}
        self.stop()
        t = time.monotonic()
        self.proc = subprocess.Popen([self.binary, 'demo-service', str(self.socket), str(os.getpid())], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, "FLEET_DEMO_PROFILE":self.profile})
        deadline = t + 3
        while time.monotonic() < deadline:
            if self.healthy():
                return {'healthy': True, 'restarted': True, 'startup_ms': round((time.monotonic()-t)*1000, 2)}
            if self.proc.poll() is not None:
                break
            time.sleep(.05)
        self.stop()
        raise RuntimeError('demo service failed its real health probe')

    def close(self):
        self.stop()
        self.temp.cleanup()


def execute(binary, demo, action):
    if action in diagnostics.DIAGNOSTICS:
        return diagnostics.execute(action, demo)
    if action in ('inventory', 'disk'):
        out = subprocess.run([str(binary), action], check=True, timeout=3, capture_output=True, text=True)
        return json.loads(out.stdout)
    if demo is None:
        raise RuntimeError('demo action is disabled locally')
    if action == 'demo_health':
        return {'healthy': demo.healthy()}
    if action == 'demo_fail':
        demo.stop()
        return {'healthy': demo.healthy(), 'stopped': True}
    if action == 'demo_recover':
        return demo.recover()
    raise RuntimeError('action denied locally')


def main():
    p = argparse.ArgumentParser()
    for x in ('target','ca','cert','key','binary'):
        p.add_argument('--'+x, required=True)
    p.add_argument('--demo-service', action='store_true')
    p.add_argument('--release-catalog', help='explicit local teaching artifact directory')
    p.add_argument('--release-state', help='explicit private persistent release directory')
    p.add_argument('--auto-recover-demo', action='store_true')
    p.add_argument('--monitor-demo', action='store_true', help='opt in to continuous demo health observations')
    p.add_argument('--lab-packages', action='store_true', help='opt in to a private alternate dpkg root')
    p.add_argument('--security-lab', action='store_true', help='opt in to fixed private integrity exercise')
    a = p.parse_args()
    if a.security_lab and not (a.release_state and a.demo_service):
        p.error('security lab requires dedicated persistent release state and demo service')
    if a.lab_packages and not (a.release_state and a.demo_service):
        p.error('package lab requires dedicated persistent release state and demo service')
    if a.release_state and not a.release_catalog:
        p.error('persistent state requires a release catalog')
    if a.monitor_demo and not (a.auto_recover_demo and a.demo_service):
        p.error("monitor requires explicit demo and auto-recovery opt-in")
    if a.auto_recover_demo and not a.demo_service:
        p.error('automatic demo recovery requires --demo-service')
    if os.geteuid() == 0:
        p.error('do not run fleet agent as root')
    binary = Path(a.binary).resolve(strict=True)
    client = Client(a.target, a.ca, a.cert, a.key)
    stopping = False
    def stop(*_):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    demo = DemoWorker(binary) if a.demo_service else None
    release = None
    config = None
    packages = None
    security = None
    try:
        if a.release_catalog:
            from .releases import ReleaseWorker
            release = ReleaseWorker(a.release_catalog, a.release_state)
            if a.lab_packages and all(os.access(p, os.X_OK) for p in ("/usr/bin/dpkg", "/usr/bin/dpkg-query", "/usr/bin/dpkg-deb")):
                packages = LabPackages(release.dir)
            if a.security_lab:
                security = SecurityLab(release, a.key)
        if demo:
            if release:
                from .configuration import DemoConfiguration
                config = DemoConfiguration(demo, release.dir)
            demo.recover()
        backoff = .25
        while not stopping:
            try:
                heartbeat = {'demo': bool(demo), 'auto_recover': a.auto_recover_demo, 'deployment': bool(release), 'packages': packages is not None, 'security': security is not None}
                if a.monitor_demo:
                    heartbeat['demo_health'] = demo.healthy()
                client.call('Heartbeat', heartbeat, timeout=3)
                job = client.call('Claim', timeout=3)
                if job:
                    try:
                        if job['action'] in SECURITY_ACTIONS:
                            if security is None:
                                raise RuntimeError('security lab disabled locally')
                            result = security.execute(job['action'])
                            ok = True  # findings are observations, not transport failures
                        elif job['action'].startswith('package_'):
                            if packages is None:
                                raise RuntimeError('isolated package actions disabled locally')
                            result = packages.execute(job['action'])
                            ok = result['healthy']
                        elif job['action'].startswith('demo_config_'):
                            if not config:
                                raise RuntimeError('configuration actions disabled locally')
                            result = config.execute(job['action'])
                            ok = result['healthy']
                        elif job['action'].startswith('release_'):
                            if not release:
                                raise RuntimeError('release actions disabled locally')
                            result = release.execute(job['action'])
                            ok = result['healthy']
                        else:
                            result = execute(binary, demo, job['action'])
                            ok = True
                    except (OSError, ValueError, RuntimeError, http.client.HTTPException, subprocess.SubprocessError):
                        # Do not publish shell output, local paths or exception internals.
                        result, ok = {'error': 'local action failed or denied'}, False
                    data = {'job_id': job['job_id'], 'token': job['token'], 'ok': ok, 'result': result}
                    try:
                        client.call('Complete', data, timeout=2)
                    except grpc.RpcError as e:
                        if e.code() not in (grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.DEADLINE_EXCEEDED):
                            raise
                        client.call('Complete', data, timeout=2)
                backoff = .25
            except grpc.RpcError as e:
                print('RPC:', e.code().name, flush=True)
                backoff = min(2, backoff*2)
            time.sleep(backoff)
    finally:
        client.close()
        if release:
            release.close()
        if demo:
            demo.close()

if __name__ == '__main__':
    main()
