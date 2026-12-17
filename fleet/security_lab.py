"""Opt-in defensive integrity exercise. Only a fixed private, non-executable fixture
is mutable. No arbitrary paths, commands, exploits, credentials or host changes.
Observations are scoped and do not establish whether an OS has been compromised.
"""
import hashlib
import os
from pathlib import Path
import secrets
import stat
import re

ACTIONS = frozenset(('security_audit', 'security_drill', 'security_repair'))
NAME = 'managed-policy.conf'
BASELINE = b'# FleetOps integrity exercise fixture\naccess=restricted\nreview=required\n'
DRIFT = b'# FleetOps harmless exercise deviation\naccess=review-required\nreview=pending\n'
EXPECTED = hashlib.sha256(BASELINE).hexdigest()
MAX_ARTIFACT = 32 * 1024 * 1024


def _read_fixed(directory, name, limit):
    """Never follow links, devices, FIFOs or hard links. Bound reads."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(name, flags, dir_fd=directory)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1 or st.st_size > limit:
            raise ValueError('unexpected file metadata')
        sha, total = hashlib.sha256(), 0
        while chunk := os.read(fd, min(65536, limit + 1 - total)):
            total += len(chunk)
            if total > limit:
                raise ValueError('file exceeds audit bound')
            sha.update(chunk)
        after = os.fstat(fd)
        if (total, st.st_mode, st.st_mtime_ns, st.st_ctime_ns) != (st.st_size, after.st_mode, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError('file changed during audit')
        return sha.hexdigest(), stat.S_IMODE(st.st_mode)
    finally:
        os.close(fd)


def _open_private(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    st = os.fstat(fd)
    if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o700:
        os.close(fd)
        raise ValueError('security lab requires private owned directory')
    return fd


class SecurityLab:
    def __init__(self, release, key):
        if os.geteuid() == 0:
            raise ValueError('security lab must be unprivileged')
        self.release = release
        self.key = Path(key)
        self.root = Path(release.dir) / 'security-lab'
        parent = _open_private(release.dir)
        try:
            try:
                os.mkdir(self.root.name, 0o700, dir_fd=parent)
                fresh = True
            except FileExistsError:
                fresh = False
            if fresh:
                self._write(BASELINE, 0o600)
        finally:
            os.close(parent)

    def _write(self, content, mode):
        d = _open_private(self.root)
        temp = '.staged-' + secrets.token_hex(8)
        created = False
        try:
            # Even a local operator's unexpected link is refused rather than followed.
            try:
                st = os.stat(NAME, dir_fd=d, follow_symlinks=False)
                if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1:
                    raise ValueError('unexpected policy entry; inspect locally')
            except FileNotFoundError:
                pass
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=d)
            created = True
            with os.fdopen(fd, 'wb') as f:
                f.write(content)
                f.flush()
                os.fchmod(f.fileno(), mode)
                os.fsync(f.fileno())
            os.replace(temp, NAME, src_dir_fd=d, dst_dir_fd=d)
            os.fsync(d)
        finally:
            try:
                if created:os.unlink(temp, dir_fd=d)
            except FileNotFoundError:
                pass
            os.close(d)

    def audit(self):
        findings = []
        policy_hash = policy_mode = None
        try:
            d = _open_private(self.root)
            try:
                policy_hash, policy_mode = _read_fixed(d, NAME, 4096)
            finally:
                os.close(d)
            if policy_hash != EXPECTED:
                findings.append('policy_digest_mismatch')
            if policy_mode != 0o600:
                findings.append('policy_permissions')
        except (OSError, ValueError):
            findings.append('policy_unreadable_or_unsafe')
        release_hash = release_mode = None
        expected_release = self.release.manifest.get(self.release.version)
        try:
            d = _open_private(self.release.dir)
            try:
                release_hash, release_mode = _read_fixed(d, 'active', MAX_ARTIFACT)
            finally:
                os.close(d)
            if release_hash != expected_release or self.release.version not in ('v1','v2'):
                findings.append('release_integrity')
            if release_mode != 0o700:
                findings.append('release_permissions')
        except (OSError, ValueError):
            findings.append('release_unreadable_or_unsafe')
        key_mode = None
        try:
            s = self.key.lstat()
            if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_nlink != 1:
                raise ValueError('unexpected key metadata')
            key_mode = stat.S_IMODE(s.st_mode)
            if key_mode != 0o600:
                findings.append('key_permissions')
        except (OSError, ValueError):
            findings.append('key_metadata_unavailable')
        facts = {}
        try:
            for line in Path('/proc/self/status').read_text().splitlines():
                key, _, value = line.partition(':')
                if key in ('CapEff','NoNewPrivs','Seccomp'):
                    facts[key] = value.strip()[:32]
        except OSError:
            pass
        if os.geteuid() == 0:
            findings.append('agent_root')
        if facts.get('CapEff') != '0000000000000000':
            findings.append('agent_capabilities_or_unknown')
        return {'policy_sha256':policy_hash, 'expected_policy_sha256':EXPECTED,
                'policy_mode':format(policy_mode,'04o') if policy_mode is not None else None,
                'policy_baseline':policy_hash == EXPECTED and policy_mode == 0o600,
                'release_sha256':release_hash,'expected_release_sha256':expected_release,
                'release_mode':format(release_mode,'04o') if release_mode is not None else None,
                'release_version':self.release.version,'key_mode':format(key_mode,'04o') if key_mode is not None else None,
                'uid':os.geteuid(),'effective_caps':facts.get('CapEff'),
                'no_new_privs':facts.get('NoNewPrivs'),'seccomp':facts.get('Seccomp'),
                'findings':findings,'status':'attention' if findings else 'checks_passed',
                'scope':'local lab controls only'}

    def execute(self, action):
        if action == 'security_drill':
            self._write(DRIFT, 0o644)
        elif action == 'security_repair':
            self._write(BASELINE, 0o600)
        elif action != 'security_audit':
            raise ValueError('unknown security lab action')
        return self.audit()


def valid_audit(result):
    """Verify the report's bounded schema and internal consistency, not attestation."""
    required = {'policy_sha256','expected_policy_sha256','policy_mode','policy_baseline',
                'release_sha256','expected_release_sha256','release_mode','release_version',
                'key_mode','uid','effective_caps','no_new_privs','seccomp','findings','status','scope'}
    if not isinstance(result, dict) or set(result) != required:
        return False
    r=result
    def value(key, pattern):
        return r[key] is None or isinstance(r[key],str) and re.fullmatch(pattern,r[key]) is not None
    if (r['expected_policy_sha256']!=EXPECTED or type(r['policy_baseline']) is not bool
        or not all(value(k,r'[a-f0-9]{64}') for k in ('policy_sha256','release_sha256','expected_release_sha256'))
        or not all(value(k,r'[0-7]{4}') for k in ('policy_mode','release_mode','key_mode'))
        or r['release_version'] not in ('v1','v2','bad',None)
        or type(r['uid']) not in (int,float) or not 0<=r['uid']<=2**32-1 or r['uid']!=int(r['uid'])
        or not value('effective_caps',r'[a-fA-F0-9]{16}')
        or r['no_new_privs'] not in ('0','1',None) or r['seccomp'] not in ('0','1','2',None)
        or r['scope']!='local lab controls only'
        or not isinstance(r['findings'],list) or not all(isinstance(f,str) for f in r['findings'])):
        return False
    if (r['policy_sha256'] is None)!=(r['policy_mode'] is None) or (r['release_sha256'] is None)!=(r['release_mode'] is None):
        return False
    findings=[]
    if r['policy_sha256'] is None:findings.append('policy_unreadable_or_unsafe')
    else:
        if r['policy_sha256']!=EXPECTED:findings.append('policy_digest_mismatch')
        if r['policy_mode']!='0600':findings.append('policy_permissions')
    if r['release_sha256'] is None:findings.append('release_unreadable_or_unsafe')
    else:
        if r['release_sha256']!=r['expected_release_sha256'] or r['release_version'] not in ('v1','v2'):findings.append('release_integrity')
        if r['release_mode']!='0700':findings.append('release_permissions')
    if r['key_mode'] is None:findings.append('key_metadata_unavailable')
    elif r['key_mode']!='0600':findings.append('key_permissions')
    if r['uid']==0:findings.append('agent_root')
    if r['effective_caps']!='0000000000000000':findings.append('agent_capabilities_or_unknown')
    return (r['findings']==findings and r['status']==('attention' if findings else 'checks_passed')
            and r['policy_baseline']==(r['policy_sha256']==EXPECTED and r['policy_mode']=='0600'))
