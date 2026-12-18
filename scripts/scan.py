"""Scan both exact local runtime image IDs before starting the candidate (CI)."""
import json
import re
import subprocess
from pathlib import Path


def scan_images(engine, env, state, candidate, postgres):
    state=Path(state)
    manifest=state/'scanned-images.json'
    # A previous attempt cannot leave a misleading success manifest.
    manifest.unlink(missing_ok=True)
    records={}
    failures=[]
    for name,ref in [('fleet',candidate),('postgres',postgres)]:
        try:
            image_id=subprocess.check_output(engine+['image','inspect','--format','{{.Id}}',ref],env=env,text=True).strip()
            if not re.fullmatch(r'sha256:[0-9a-f]{64}',image_id):
                raise RuntimeError('expected local image ID')
            records[name]={'reference':ref,'image_id':image_id}
            base=['trivy','image','--image-src','docker','--scanners','vuln','--timeout','10m']
            # Preserve the full report and SBOM even when a vulnerability blocks release.
            subprocess.run(base+['--format','json','--output',str(state/f'{name}-vulnerabilities.json'),image_id],env=env,check=True)
            subprocess.run(['trivy','image','--image-src','docker','--format','cyclonedx','--timeout','10m','--output',str(state/f'{name}-sbom.json'),image_id],env=env,check=True)
            for severity,flags in [('CRITICAL',[]),('HIGH',['--ignore-unfixed'])]:
                result=subprocess.run(base+['--severity',severity,*flags,'--exit-code','1',image_id],env=env,check=False)
                if result.returncode:
                    failures.append(f'{name}: {severity} gate exited {result.returncode}')
        except (OSError,subprocess.SubprocessError,RuntimeError) as exc:
            failures.append(f'{name}: scan could not complete ({type(exc).__name__})')
    if failures:
        raise RuntimeError('Image verification blocked: '+'; '.join(failures))
    manifest.write_text(json.dumps(records,indent=2)+'\n')
