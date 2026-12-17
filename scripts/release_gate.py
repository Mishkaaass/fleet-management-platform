#!/usr/bin/env python3
"""Exact-source local review and GitHub release gate. No force push or remote overwrite."""
import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import re
import shutil
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REPO = 'Mishkaaass/fleet-management-platform'
TAG = 'v1.0.0'
MANIFEST = 'docs/publication-files.txt'
RECEIPT = '.lab/release-review.json'
GATES = {'source-and-protocol', 'process-reference', 'browser-process-reference',
         'supply-chain', 'container-fleet-reference'}


def source_identity(root=ROOT):
    """Hash reviewed text paths and bytes, excluding all private runtime output."""
    paths = (root / MANIFEST).read_text().splitlines()
    if paths != sorted(set(paths)) or MANIFEST not in paths:
        raise ValueError('invalid or unsorted source manifest')
    sha = hashlib.sha256()
    for name in paths:
        p = PurePosixPath(name)
        if (not name or not p.parts or p.is_absolute() or '..' in p.parts or '.' in p.parts
                or p.as_posix() != name or p.parts[0] in {'.git', '.lab', '.venv'}):
            raise ValueError('unsafe source path')
        file = root / name
        if any((root.joinpath(*p.parts[:i])).is_symlink() for i in range(1,len(p.parts)+1)) or not file.is_file():
            raise ValueError('non-regular source: ' + name)
        data = file.read_bytes()
        if len(data) > 512 * 1024 or b'\0' in data:
            raise ValueError('unexpected binary or oversized source: ' + name)
        sha.update(name.encode() + b'\0' + str(len(data)).encode() + b'\0' + data)
    return sha.hexdigest()


def run(*args, capture=False):
    return subprocess.run(args, cwd=ROOT, check=True, text=True, stdout=subprocess.PIPE if capture else None).stdout


def read_json(*args):
    return json.loads(run(*args, capture=True))


def verify_receipt(receipt, identity):
    if (receipt.get('source_sha256') != identity or receipt.get('backend') != 'postgresql'
            or receipt.get('nodes') != 4 or receipt.get('direct_browser') is not True
            or receipt.get('full_fleet') is not True or receipt.get('passed') is not True):
        raise RuntimeError('missing successful four-node PostgreSQL review for these exact source files')


def review(sudo=False, docker=True):
    identity = source_identity()
    receipt = ROOT / RECEIPT
    receipt.parent.mkdir(mode=0o700, exist_ok=True)
    if receipt.exists():
        # Invalidate previous approval before starting a fresh review.
        receipt.unlink()
    args = ['bash','scripts/review.sh']
    if docker: args.append('--docker')
    if sudo: args.append('--linux-sudo')
    run(*args)
    if identity != source_identity():
        raise RuntimeError('source changed during review; no receipt issued')
    data = {'source_sha256':identity,'backend':'postgresql' if docker else 'sqlite',
            'nodes':4,'direct_browser':True,'full_fleet':True,'passed':True,
            'verified_at':dt.datetime.now(dt.timezone.utc).isoformat()}
    fd,tmp = tempfile.mkstemp(dir=receipt.parent,prefix='review-')
    with os.fdopen(fd,'w') as out: json.dump(data,out,indent=2);out.write('\n')
    os.replace(tmp,receipt)
    print('Verified source:',identity)
    print('Private local review receipt:',RECEIPT)


def auth():
    if run('gh','api','user','--jq','.login',capture=True).strip() != REPO.split('/')[0]:
        raise RuntimeError('unexpected GitHub account; authenticate to ' + REPO.split('/')[0])


def check_origin():
    urls = run('git','remote','get-url','--all','origin',capture=True).splitlines()
    push = run('git','remote','get-url','--push','--all','origin',capture=True).splitlines()
    allowed = {f'https://github.com/{REPO}', f'https://github.com/{REPO}.git',f'git@github.com:{REPO}.git'}
    if len(urls)!=1 or len(push)!=1 or urls[0] not in allowed or push[0] not in allowed:
        raise RuntimeError('origin does not match the exact portfolio repository')


def current_sha():
    if run('git','branch','--show-current',capture=True).strip() != 'main':
        raise RuntimeError('main branch required')
    if run('git','status','--porcelain',capture=True).strip():
        raise RuntimeError('working tree is not clean')
    return run('git','rev-parse','HEAD',capture=True).strip()


def check_index_bytes(root=ROOT):
    # Git clean filters or working-tree normalization must not change the reviewed bytes.
    for name in (root/MANIFEST).read_text().splitlines():
        indexed = subprocess.check_output(['git','show',':'+name],cwd=root)
        if indexed != (root/name).read_bytes():
            raise RuntimeError('index differs from reviewed source: '+name)


def scan_reviewed_source():
    # Scan only the manifest, with the same checksum-verified Trivy release as CI.
    # No .lab, credentials, git history, global installation or root access.
    with tempfile.TemporaryDirectory(prefix='fleet-prepublish-') as d:
        base=Path(d);source=base/'source';source.mkdir()
        for name in (ROOT/MANIFEST).read_text().splitlines():
            target=source/name;target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ROOT/name,target)
        env={k:v for k,v in os.environ.items() if not k.startswith('TRIVY_')}
        env.update(RUNNER_TEMP=str(base),GITHUB_PATH=str(base/'tool-path'),TRIVY_CACHE_DIR=str(base/'cache'))
        subprocess.run(['bash',str(ROOT/'scripts/setup-trivy.sh')],cwd=ROOT,env=env,check=True)
        report=base/'secret-report.json'
        result=subprocess.run([str(base/'fleet-tools/trivy'),'fs','--scanners','secret',
            '--exit-code','1','--format','json','--output',str(report),str(source)],
            cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
        if result.returncode or not report.is_file():
            raise RuntimeError('pre-publication secret scan failed; nothing was pushed. Inspect the manifest privately.')
        print('Pinned Trivy source secret scan passed.')


def check_new_history(remote_sha, sha):
    # On a new public repository, never expose unrelated local commit history.
    if remote_sha == sha:
        return
    if remote_sha is None:
        if run('git','rev-list','--count',sha,capture=True).strip() != '1':
            raise RuntimeError('new publication must contain only the reviewed initial commit')
        refs=run('git','for-each-ref','--format=%(refname)','refs/heads','refs/tags',capture=True).splitlines()
        if refs != ['refs/heads/main']:
            raise RuntimeError('unexpected branches or tags in new publication')
    else:
        # The existing public history stays unchanged; allow only one reviewed new commit.
        parent=run('git','rev-list','--parents','-n','1',sha,capture=True).split()
        if parent != [sha,remote_sha]:
            raise RuntimeError('remote main is not the direct parent of the reviewed commit')


def publish():
    verify_receipt(json.loads((ROOT/RECEIPT).read_text()),source_identity())
    auth()
    # Only allow new repositories or an already explicitly configured exact origin.
    if not (ROOT/'.git').exists():
        run('git','init','-b','main')
    if Path(run('git','rev-parse','--show-toplevel',capture=True).strip()).resolve() != ROOT:
        raise RuntimeError('refusing to publish from a parent repository')
    if run('git','branch','--show-current',capture=True).strip()!='main':
        raise RuntimeError('main branch required')
    remotes=run('git','remote',capture=True).splitlines()
    remote_sha=None
    if remotes:
        if remotes!=['origin']:raise RuntimeError('unexpected remotes; no changes pushed')
        check_origin()
        if read_json('gh','repo','view',REPO,'--json','visibility')['visibility']!='PUBLIC':
            raise RuntimeError('existing repository is not public; no visibility change made')
        remote=run('git','ls-remote','--heads','origin','refs/heads/main',capture=True).split()
        if remote:
            if len(remote)!=2 or remote[1]!='refs/heads/main':raise RuntimeError('unexpected remote ref')
            remote_sha=remote[0]
    run('git','--literal-pathspecs','add','--pathspec-from-file='+MANIFEST)
    run(sys.executable,'scripts/check-publication.py')
    check_index_bytes()
    verify_receipt(json.loads((ROOT/RECEIPT).read_text()),source_identity())
    # Untracked unexpected files are not added. Refuse to proceed if anything
    # outside the reviewed index remains visible to git.
    if run('git','ls-files','--others','--exclude-standard',capture=True).strip():
        raise RuntimeError('unexpected untracked files; inspect before publication')
    if run('git','diff','--name-only',capture=True).strip():
        raise RuntimeError('unstaged source changes; review again')
    if run('git','diff','--cached','--name-only',capture=True).strip():
        run('git','commit','-m','FleetOps: verified release candidate')
    sha=current_sha()
    check_new_history(remote_sha,sha)
    scan_reviewed_source()
    if sha != current_sha():raise RuntimeError('source changed during scan; no push')
    verify_receipt(json.loads((ROOT/RECEIPT).read_text()),source_identity())
    if remotes:
        run('git','push','-u','origin','main')
    else:
        # GitHub refuses an existing repository name; never attach/overwrite it.
        run('gh','repo','create',REPO,'--public','--source=.','--remote=origin','--push',
            '--description','Secure Linux fleet orchestration, progressive deployments and automated recovery')
    print('Published candidate commit:',sha)
    print('CI: https://github.com/'+REPO+'/actions')
    print('Run: python3 scripts/release_gate.py release  # only after CI succeeds')


def verified_run(runs, jobs, sha):
    if not runs:raise RuntimeError('no push workflow for this exact commit')
    latest=runs[0]
    if latest.get('headSha')!=sha or latest.get('status')!='completed' or latest.get('conclusion')!='success':
        raise RuntimeError('latest workflow is not successful for this commit')
    names={j.get('name') for j in jobs}
    if len(jobs)!=len(GATES) or names!=GATES or any(j.get('status')!='completed' or j.get('conclusion')!='success' for j in jobs):
        raise RuntimeError('all five named CI jobs must complete successfully')
    return latest['databaseId']


def collect_sboms(downloaded, output):
    """Copy only the CycloneDX files and image IDs from the verified CI run.

    No container logs, keys, database contents or arbitrary artifact files are
    included. Separate scan groups stay separate rather than implying identical
    image IDs across independent builds.
    """
    groups=sorted(downloaded.rglob('scanned-images.json'))
    if not groups:
        raise RuntimeError('verified CI artifact contains no image scan manifests')
    assets=[]
    seen=set()
    for manifest in groups:
        project=manifest.parent.name
        if not re.fullmatch(r'fleet-cluster-[0-9a-f]{12}',project) or project in seen:
            raise RuntimeError('unexpected scan group in verified CI artifact')
        seen.add(project)
        if manifest.is_symlink() or not manifest.is_file():
            raise RuntimeError('invalid image scan manifest')
        records=json.loads(manifest.read_text())
        if set(records)!={'fleet','postgres'} or any(
            not isinstance(r,dict) or not re.fullmatch(r'sha256:[0-9a-f]{64}',r.get('image_id',''))
            for r in records.values()):
            raise RuntimeError('invalid scanned image identities')
        for role in ('fleet','postgres'):
            src=manifest.parent/(role+'-sbom.json')
            if src.is_symlink() or not src.is_file() or not 0<src.stat().st_size<=32*1024*1024:
                raise RuntimeError('missing or invalid exact-image SBOM')
            bom=json.loads(src.read_text())
            if bom.get('bomFormat')!='CycloneDX':
                raise RuntimeError('expected CycloneDX SBOM')
            dst=output/(project+'-'+role+'-sbom.json')
            shutil.copyfile(src,dst);assets.append(str(dst))
        # Retain only the measured immutable IDs, not local image references.
        dst=output/(project+'-image-identities.json')
        dst.write_text(json.dumps({k:v['image_id'] for k,v in records.items()},indent=2)+'\n')
        assets.append(str(dst))
    return assets


def release():
    auth(); check_origin(); sha=current_sha()
    run(sys.executable,'scripts/check-publication.py')
    check_index_bytes()
    verify_receipt(json.loads((ROOT/RECEIPT).read_text()),source_identity())
    remote=run('git','ls-remote','--heads','origin','refs/heads/main',capture=True).split()
    if remote!=[sha,'refs/heads/main']:raise RuntimeError('remote main is not the reviewed local commit')
    runs=read_json('gh','run','list','--repo',REPO,'--workflow','ci.yml','--event','push','--commit',sha,'--limit','10','--json','databaseId,headSha,status,conclusion')
    if not runs:raise RuntimeError('no push workflow for this exact commit')
    jobs=read_json('gh','run','view',str(runs[0]['databaseId']),'--repo',REPO,'--json','jobs')['jobs']
    rid=verified_run(runs,jobs,sha)
    if run('git','ls-remote','--tags','origin','refs/tags/'+TAG,capture=True).strip():
        raise RuntimeError('release tag already exists; refusing to replace it')
    with tempfile.TemporaryDirectory(prefix='fleet-release-') as tmp:
        base=Path(tmp);downloaded=base/'artifact';downloaded.mkdir();output=base/'assets';output.mkdir()
        run('gh','run','download',str(rid),'--repo',REPO,'--name','fleet-verified-lab-evidence','--dir',str(downloaded))
        assets=collect_sboms(downloaded,output)
        # A successful verified run is required, even if the temporary CI artifact expired.
        if sha!=current_sha():raise RuntimeError('source changed during artifact download')
        verify_receipt(json.loads((ROOT/RECEIPT).read_text()),source_identity())
        remote=run('git','ls-remote','--heads','origin','refs/heads/main',capture=True).split()
        if remote!=[sha,'refs/heads/main']:raise RuntimeError('remote main changed during artifact download')
        # Create a draft first; a failed asset upload must not advertise a stable release.
        run('gh','release','create',TAG,*assets,'--repo',REPO,'--target',sha,'--title','FleetOps '+TAG,'--notes-file','docs/RELEASE.md','--draft')
        run('gh','release','edit',TAG,'--repo',REPO,'--draft=false')
    print('Released',TAG,'for',sha,'after CI run',rid)


def profile_content(text, run_id):
    """Insert two FleetOps entries, preserving every unrelated profile line."""
    if type(run_id) is not int or run_id<=0:
        raise ValueError('invalid CI run id')
    url='https://github.com/'+REPO
    row='| Linux fleet operations | [FleetOps]('+url+') | Secure remote diagnostics, progressive software and configuration changes, isolated package lifecycle, defensive integrity audits and verified recovery. |\n'
    evidence='- **FleetOps:** [stable v1.0.0]('+url+'/releases/tag/'+TAG+') and [five passing CI gates]('+url+'/actions/runs/'+str(run_id)+'); four-agent PostgreSQL acceptance and scoped security exercises. Local lab, not production certification.\n'
    table='## Selected engineering projects\n\n| Area | Project | What to explore |\n| --- | --- | --- |\n'
    section='## Engineering evidence\n\n'
    if text.count(table)!=1 or text.count(section)!=1:
        raise RuntimeError('unexpected profile README structure; no profile change made')
    if row not in text:
        if url in text.split(section,1)[0]:
            raise RuntimeError('FleetOps already has a different profile project entry')
        text=text.replace(table,table+row,1)
    if evidence not in text:
        if '- **FleetOps:**' in text:
            raise RuntimeError('FleetOps already has a different profile evidence entry')
        text=text.replace(section,section+evidence,1)
    return text


def portfolio():
    """Explicitly update the verified owner's profile only after a stable release."""
    auth();check_origin();sha=current_sha()
    verify_receipt(json.loads((ROOT/RECEIPT).read_text()),source_identity())
    info=read_json('gh','release','view',TAG,'--repo',REPO,'--json','tagName,isDraft,isPrerelease,url')
    if info.get('tagName')!=TAG or info.get('isDraft') is not False or info.get('isPrerelease') is not False:
        raise RuntimeError('stable FleetOps release not published')
    refs=run('git','ls-remote','origin','refs/tags/'+TAG,'refs/tags/'+TAG+'^{}',capture=True).splitlines()
    refmap={ref:oid for oid,ref in (line.split() for line in refs)}
    if refmap.get('refs/tags/'+TAG+'^{}',refmap.get('refs/tags/'+TAG))!=sha:
        raise RuntimeError('release tag does not match reviewed commit')
    runs=read_json('gh','run','list','--repo',REPO,'--workflow','ci.yml','--event','push','--commit',sha,'--limit','10','--json','databaseId,headSha,status,conclusion')
    if not runs:raise RuntimeError('no verified CI run for published commit')
    jobs=read_json('gh','run','view',str(runs[0]['databaseId']),'--repo',REPO,'--json','jobs')['jobs']
    rid=verified_run(runs,jobs,sha)
    run('gh','repo','edit',REPO,'--add-topic','linux,fleet-management,devops,python,golang,grpc,postgresql,docker,observability,cybersecurity,automation')
    endpoint='repos/'+REPO.split('/')[0]+'/'+REPO.split('/')[0]+'/contents/README.md'
    record=read_json('gh','api',endpoint+'?ref=main')
    if record.get('encoding')!='base64' or not re.fullmatch(r'[0-9a-f]{40}',record.get('sha','')):
        raise RuntimeError('unexpected profile README response')
    original=base64.b64decode(record['content']).decode('utf-8')
    updated=profile_content(original,rid)
    if updated!=original:
        payload={'message':'Add verified FleetOps project to engineering portfolio','content':base64.b64encode(updated.encode()).decode(),'sha':record['sha'],'branch':'main'}
        subprocess.run(['gh','api','--method','PUT',endpoint,'--input','-'],cwd=ROOT,input=json.dumps(payload),text=True,check=True,stdout=subprocess.DEVNULL)
    print('Portfolio updated: https://github.com/'+REPO.split('/')[0])
    print('Stable project: '+info['url'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    r=sub.add_parser('review');r.add_argument('--linux-sudo',action='store_true');r.add_argument('--process',action='store_true')
    pub=sub.add_parser('publish');pub.add_argument('--public',action='store_true',required=True)
    sub.add_parser('release')
    sub.add_parser('portfolio')
    a=p.parse_args()
    if os.geteuid()==0:p.error('run as normal Linux user')
    try:
        if a.command=='review':
            if a.process and a.linux_sudo:p.error('--linux-sudo requires Docker review')
            review(a.linux_sudo,not a.process)
        elif a.command=='publish':publish()
        elif a.command=='release':release()
        else:portfolio()
    except (OSError,ValueError,RuntimeError,subprocess.CalledProcessError,KeyError) as e:
        print('Release gate stopped:',str(e),file=sys.stderr);raise SystemExit(1) from None

if __name__=='__main__':main()
