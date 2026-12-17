"""Scan exact local image IDs before the release-candidate runtime drill (CI)."""
import json
import subprocess
from pathlib import Path


def scan_images(engine, env, state, candidate, postgres):
    state=Path(state)
    records={}
    for name,ref in [('fleet',candidate),('postgres',postgres)]:
        image_id=subprocess.check_output(engine+['image','inspect','--format','{{.Id}}',ref],env=env,text=True).strip()
        if not image_id.startswith('sha256:') or len(image_id)!=71:
            raise RuntimeError('expected local image ID')
        records[name]={'reference':ref,'image_id':image_id}
        base=['trivy','image','--image-src','docker','--scanners','vuln','--timeout','10m']
        # Preserve the full report, including unfixed HIGH findings.
        subprocess.run(base+['--format','json','--output',str(state/f'{name}-vulnerabilities.json'),image_id],env=env,check=True)
        subprocess.run(base+['--severity','CRITICAL','--exit-code','1',image_id],env=env,check=True)
        subprocess.run(base+['--severity','HIGH','--ignore-unfixed','--exit-code','1',image_id],env=env,check=True)
        subprocess.run(['trivy','image','--image-src','docker','--format','cyclonedx','--timeout','10m','--output',str(state/f'{name}-sbom.json'),image_id],env=env,check=True)
    (state/'scanned-images.json').write_text(json.dumps(records,indent=2)+'\n')
