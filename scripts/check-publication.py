#!/usr/bin/env python3
"""Fail closed if a tracked path is outside the reviewed source manifest."""
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
MANIFEST='docs/publication-files.txt'

# Patterns are checked on staged blobs, not ignored local state. This is a
# secondary guard, not a replacement for the pinned secret scanner.
SECRET_PATTERNS=(
    rb'gh[pousr]_[A-Za-z0-9]{30,}', rb'github_pat_[A-Za-z0-9_]{30,}',
    rb'(?:AKIA|ASIA)[A-Z0-9]{16}', rb'xox[baprs]-[A-Za-z0-9-]{15,}',
    rb'http://127\.0\.0\.1:\d+/#[-A-Za-z0-9_]{30,}',
    rb'-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----',
)


def contains_secret(data):
    return any(re.search(pattern,data) for pattern in SECRET_PATTERNS)


def main():
    expected=set((ROOT/MANIFEST).read_text().splitlines())
    if MANIFEST not in expected or not expected:
        raise SystemExit('invalid source manifest')
    if any(not p or PurePosixPath(p).is_absolute() or '..' in PurePosixPath(p).parts or p.startswith(('.lab/','.git/','.venv/')) for p in expected):
        raise SystemExit('unsafe manifest path')
    index=subprocess.check_output(['git','ls-files','-z','--stage'],cwd=ROOT).decode().split('\0')
    actual={}
    for record in filter(None,index):
        metadata,name=record.split('\t',1)
        mode,sha,stage=metadata.split()
        if mode not in ('100644','100755') or stage!='0':
            raise SystemExit('non-regular or conflicted index entry: '+name)
        actual[name]=sha
    if set(actual)!=expected:
        raise SystemExit('publication boundary mismatch: missing='+str(sorted(expected-set(actual)))+' unexpected='+str(sorted(set(actual)-expected)))
    for name,sha in actual.items():
        data=subprocess.check_output(['git','cat-file','blob',sha],cwd=ROOT)
        if len(data)>512*1024 or b'\0' in data:
            raise SystemExit('unexpected binary or oversized file: '+name)
        if contains_secret(data):
            raise SystemExit('credential pattern in '+name+'; inspect privately')
    print(f'Publication boundary verified: {len(actual)} explicitly reviewed text files.')

if __name__=='__main__':main()
