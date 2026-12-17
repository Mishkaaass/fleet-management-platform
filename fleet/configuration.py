"""Manage only the dedicated demo worker; persist settings in its private state."""
import json
import os
import stat
import tempfile
from .agent import UnixHTTP
from .config_policy import PROFILES, config_proof


class DemoConfiguration:
    def __init__(self, worker, directory):
        self.worker = worker
        self.path = directory / 'demo-profile.json'
        if self.path.exists() or self.path.is_symlink():
            st = self.path.lstat()
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077 or st.st_size > 256:
                raise ValueError('invalid persisted demo configuration')
            profile = json.loads(self.path.read_text())['profile']
            if profile not in PROFILES:
                raise ValueError('unknown persisted demo configuration')
            worker.profile = profile

    def persist(self, profile):
        fd, name = tempfile.mkstemp(prefix='profile-', dir=self.path.parent)
        try:
            with os.fdopen(fd, 'w') as f:
                json.dump({'profile':profile}, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(name, self.path)
            dfd = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def probe(self):
        if not self.worker.healthy():
            return {'healthy': False}
        conn = UnixHTTP(self.worker.socket)
        try:
            conn.request('GET', '/config')
            response = conn.getresponse()
            measured = json.loads(response.read(1024))
        finally:
            conn.close()
        expected = config_proof(self.worker.profile)
        if response.status != 200 or measured != {k:v for k,v in expected.items() if k not in ('healthy','sha256')}:
            raise ValueError('runtime settings differ from requested configuration')
        return expected

    def apply(self, profile):
        if profile not in PROFILES:
            raise ValueError('unknown profile')
        before = self.worker.profile
        if before == profile and self.probe().get('healthy'):
            return self.probe()
        try:
            self.persist(profile)
            self.worker.stop()
            self.worker.profile = profile
            self.worker.recover()
            result = self.probe()
            if not result.get('healthy'):
                raise RuntimeError('configuration health check failed')
            return result
        except Exception:
            # Best effort local restoration; controller also schedules rollback.
            self.persist(before)
            self.worker.stop()
            self.worker.profile = before
            self.worker.recover()
            raise

    def execute(self, action):
        if action == 'demo_config_probe':
            return self.probe()
        if action.startswith('demo_config_apply_'):
            return self.apply(action.removeprefix('demo_config_apply_'))
        raise ValueError('configuration action denied')
