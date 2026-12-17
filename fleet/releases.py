"""Fixed, locally staged teaching artifacts. No network fetch or arbitrary commands."""
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import time
from .agent import DemoWorker, UnixHTTP

VERSIONS = ('v1', 'v2', 'bad')
RELEASE_ACTIONS = frozenset(['release_probe', *('release_install_' + v for v in VERSIONS)])


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


class ReleaseWorker:
    def __init__(self, catalog, state=None):
        self.catalog = Path(catalog).resolve(strict=True)
        self.manifest = json.loads((self.catalog/'manifest.json').read_text())
        if set(self.manifest) != set(VERSIONS) or len(set(self.manifest.values())) != len(VERSIONS):
            raise ValueError('invalid local catalog')
        self.temp = None
        self.lock = None
        self.worker = None
        self.version = None
        try:
            if state is None:
                self.temp = tempfile.TemporaryDirectory(prefix='fleet-release-')
                self.dir = Path(self.temp.name)
            else:
                self.dir = Path(state)
                self.dir.mkdir(mode=0o700, exist_ok=True)
                st = self.dir.lstat()
                if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                    raise ValueError('persistent release state must be a private owned directory')
                fd = os.open(self.dir/'lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
                self.lock = os.fdopen(fd, 'r+b')
                fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            active = self.dir/'active'
            self.worker = DemoWorker(active)
            if active.exists() or active.is_symlink():
                st = active.lstat()
                if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                    raise ValueError('invalid persistent active artifact')
                value = digest(active)
                self.version = next((v for v, h in self.manifest.items() if h == value), None)
                if self.version is None:
                    raise ValueError('unknown persisted artifact digest; refusing to execute')
                self._verify(self.version)
                # Recover the exact version, even if unhealthy. Do not hide a
                # failed deployment by silently replacing it with v1 on restart.
                self._start()
            elif not self.install('v1')['healthy']:
                raise RuntimeError('initial release is unhealthy')
        except BaseException:
            self.close()
            raise

    def _start(self):
        self.worker.proc = subprocess.Popen([self.worker.binary, 'demo-service', str(self.worker.socket), str(os.getpid())], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, "FLEET_DEMO_PROFILE":"standard"})
        deadline = time.monotonic()+2
        while time.monotonic() < deadline:
            result = self.probe()
            if result['healthy']:
                return result
            if self.worker.proc.poll() is not None:
                break
            time.sleep(.05)
        return self.probe()

    def _verify(self, version):
        if version not in VERSIONS:
            raise ValueError('unknown release')
        source = self.catalog/version
        if digest(source) != self.manifest[version]:
            raise ValueError('release digest mismatch')
        return source

    def probe(self):
        active = self.dir/'active'
        result = {'version': self.version or 'none', 'healthy': False}
        if self.version is None or not active.exists():
            return result
        result['sha256'] = digest(active)
        if result['sha256'] != self.manifest[self.version]:
            return result
        if self.worker.proc is None or self.worker.proc.poll() is not None:
            return result
        conn = UnixHTTP(self.worker.socket)
        try:
            conn.request('GET', '/health')
            response = conn.getresponse()
            data = json.loads(response.read(256))
            result['healthy'] = response.status == 200 and data == {'status':'healthy','version':self.version}
        except (OSError, ValueError, http.client.HTTPException):
            pass
        finally:
            conn.close()
        return result

    def install(self, version):
        source = self._verify(version)
        if self.version == version and self.probe()['healthy']:
            return self.probe()
        # Verify the copy before replacing the private active executable.
        # Stage in the same filesystem, avoid following stale symlinks and
        # sync file/directory before reporting success across process restarts.
        fd, name = tempfile.mkstemp(prefix='staged-', dir=self.dir)
        staged = Path(name)
        try:
            with os.fdopen(fd, 'wb') as out, source.open('rb') as inp:
                shutil.copyfileobj(inp, out)
                os.fchmod(out.fileno(), 0o700)
                out.flush()
                os.fsync(out.fileno())
            if digest(staged) != self.manifest[version]:
                raise ValueError('staged digest mismatch')
            self.worker.stop()
            os.replace(staged, self.dir/'active')
            dfd = os.open(self.dir, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
            self.version = version
            return self._start()
        finally:
            staged.unlink(missing_ok=True)

    def execute(self, action):
        if action == 'release_probe':
            return self.probe()
        if action in RELEASE_ACTIONS:
            return self.install(action.removeprefix('release_install_'))
        raise ValueError('action denied')

    def close(self):
        if self.worker:
            self.worker.close()
        if self.lock:
            self.lock.close()
        if self.temp:
            self.temp.cleanup()
