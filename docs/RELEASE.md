## FleetOps 1.0

Independent, local Linux fleet-management engineering lab. This release packages a real authenticated control plane, Linux agents, progressive software/configuration/package changes, automatic recovery, persistent jobs and a bilingual operator console.

### First-run experience

The console now opens to a guided first shift: one suggested action at a time, scoped instructions on the target page, verified progress, adjacent previous/next navigation, a numbered step plan, a non-destructive Start over control and free exploration. Navigation cannot silently approve or submit work; previously verified evidence remains intact. Approval boundaries remain unchanged.

### What to try

- Discover and inspect four Linux agents; run scoped diagnostics and compare package inventory.
- Approve a pilot update, converge measured version/configuration drift and inspect actual audit events.
- Install, upgrade, roll back and remove the isolated teaching Debian package.
- Inject a controlled service failure or bad release; inspect the exact restored artifact and final health.
- Audit measured file integrity and Linux process controls, investigate a harmless scoped deviation, and verify restoration of the private fixture.
- Replay real controller events without repeating work.

Start with `bash scripts/start-experience.sh --nodes 4 --docker` (append `--linux-sudo` only if needed). A local process mode is also available. Read the [reviewer walkthrough](REVIEW.md) and [security boundary](../SECURITY.md).

The release gate requires a four-node direct-browser PostgreSQL review for the exact source and successful completion of the five named GitHub Actions jobs, including source/dependency scans, runtime-image scans and SBOM generation. These checks are not a claim of zero vulnerabilities or production readiness.

This is an isolated lab, not a production SSH broker, unrestricted host package manager, durable maintenance scheduler or physical-server reboot service. All state-changing exercises target the dedicated demo environment.

### Publish and retain supply-chain evidence (repository owner)

```bash
python3 scripts/release_gate.py review --linux-sudo
python3 scripts/release_gate.py publish --public
# Watch the ci.yml push workflow for the exact published commit.
# Only after every job succeeds:
python3 scripts/release_gate.py release
```

Omit `--linux-sudo` if the local Docker socket is directly accessible. An
interrupted or failed review produces no successful review receipt. A successful
CI artifact must still be available (retention: seven days). The release gate
copies only the CycloneDX SBOMs and immutable image identities from that exact
successful run into the draft release, then publishes the draft. It does not
include database state, credentials, logs or arbitrary lab files. A failed
asset upload leaves a draft; investigate it before attempting publication again.

After the stable release is visible, the owner may explicitly run `python3 scripts/release_gate.py portfolio`. It verifies the published tag, the exact CI commit and local review before adding repository topics and two FleetOps entries to the existing profile README. Unrelated profile content is retained; unexpected or conflicting profile structure stops the update.
