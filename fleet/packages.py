"""Data-only Debian teaching packages in a private, unprivileged alternate root.
No downloaded packages, scripts, dependencies, arbitrary package names or host DB.
"""
import hashlib
import os
from pathlib import Path
import stat
import subprocess
import tempfile

NAME = 'fleet-maintenance-demo'
VERSIONS = {'v1':'1.0-1', 'v2':'2.0-1', 'bad':'3.0-1', 'absent':None}
TARGETS = tuple('package_'+v for v in VERSIONS)
PAYLOAD = Path('usr/share/fleet-maintenance/version.txt')
ENV = {'PATH':'/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL':'C', 'HOME':'/nonexistent'}


def content(version):
    return ('fleet-maintenance:'+version+'\n').encode() if version!='bad' else b'invalid lab payload\n'


def proof(version):
    return {'package':NAME,'version':version,'debian_version':VERSIONS[version] or 'not installed',
            'sha256':hashlib.sha256(b'' if version=='absent' else content(version)).hexdigest(),
            'healthy':version!='bad'}


def valid_package(result, expected=None):
    version=result.get('version')
    return (type(version) is str and version in ('v1','v2','absent') and
            (expected is None or version==expected) and result==proof(version))


class LabPackages:
    def __init__(self, state):
        if os.geteuid()==0:
            raise RuntimeError('package lab must be unprivileged')
        self.root=Path(state)/'package-root'
        self.root.mkdir(mode=0o700,exist_ok=True)
        self._validate_root()
        self.db=self.root/'var/lib/dpkg'
        self.db.mkdir(parents=True,exist_ok=True)
        self.log=self.root/'dpkg.log'
        status=self.db/'status'
        if not status.exists():
            # Initialize only a new empty alternate database. Never reset a damaged DB.
            if any(self.db.iterdir()):raise RuntimeError('package database missing status')
            status.touch(mode=0o600,exist_ok=False)

    def _validate_root(self):
        s=self.root.lstat()
        if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
            raise RuntimeError('invalid alternate package root')
        # Manual local shell is a trusted operator; refuse unusual existing paths
        # rather than letting a package action follow links out of this directory.
        for p in self.root.rglob('*'):
            s=p.lstat()
            if not (stat.S_ISDIR(s.st_mode) or stat.S_ISREG(s.st_mode)) or s.st_uid!=os.getuid() or (stat.S_ISREG(s.st_mode) and s.st_nlink!=1):
                raise RuntimeError('unexpected package-root entry')

    def _run(self, args, check=True):
        return subprocess.run(args,env=ENV,stdin=subprocess.DEVNULL,capture_output=True,text=True,check=check,timeout=3)

    def probe(self):
        self._validate_root()
        q=self._run(['/usr/bin/dpkg-query','--admindir='+str(self.db),'-W','-f=${db:Status-Abbrev}\t${Version}',NAME],False)
        path=self.root/PAYLOAD
        if q.returncode==1 and 'no packages found matching '+NAME in q.stderr and not path.exists():
            return proof('absent')
        if q.returncode!=0:raise RuntimeError('alternate package database query failed')
        status,sep,deb=q.stdout.partition('\t')
        version=next((v for v,d in VERSIONS.items() if d==deb),None)
        if status.strip()!='ii' or version not in ('v1','v2','bad') or not path.is_file() or path.stat().st_size>1024:
            raise RuntimeError('package status or payload not verified')
        actual=hashlib.sha256(path.read_bytes()).hexdigest()
        return {**proof(version),'sha256':actual,'healthy':version!='bad' and actual==proof(version)['sha256']}

    def apply(self,version):
        if version not in VERSIONS:raise ValueError('unknown package target')
        self._validate_root()
        args=['/usr/bin/dpkg','--root='+str(self.root),'--log='+str(self.log),'--force-not-root','--no-triggers']
        if version=='absent':
            self._run([*args,'--purge',NAME])
        else:
            # Build from fixed source bytes, no maintainer scripts or dependencies.
            # Keep the archive outside the alternate root and never accept uploads.
            with tempfile.TemporaryDirectory(prefix='fleet-deb-') as tmp:
                tree=Path(tmp)/'tree';control=tree/'DEBIAN';control.mkdir(parents=True)
                (control/'control').write_text(f'Package: {NAME}\nVersion: {VERSIONS[version]}\nArchitecture: all\nMaintainer: Fleet Lab <lab@example.invalid>\nDescription: Data-only isolated fleet maintenance exercise\n')
                payload=tree/PAYLOAD;payload.parent.mkdir(parents=True);payload.write_bytes(content(version))
                archive=Path(tmp)/'demo.deb'
                self._run(['/usr/bin/dpkg-deb','--root-owner-group','--build',str(tree),str(archive)])
                self._run([*args,'--install',str(archive)])
        return self.probe()

    def execute(self,action):
        if action=='package_probe':return self.probe()
        if action in ('package_apply_'+v for v in VERSIONS):return self.apply(action.removeprefix('package_apply_'))
        raise ValueError('unknown package action')
