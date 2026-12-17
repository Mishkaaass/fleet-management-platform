# Phase 2 — progressive software delivery

This is a local teaching lab, not a remote package manager. It compiles three
actual Go service binaries from reviewed local source: `v1`, `v2`, and `bad`.
The last returns HTTP 503. A local manifest records SHA-256 for each artifact;
it is not cryptographically signed. The agent accepts no URLs, commands,
paths or arbitrary executable content from the controller. Release activation
is enabled only with `--release-catalog` in the private lab.

## Quick acceptance

```bash
make test
python scripts/lab.py rollout-demo --nodes 8
```

The demo upgrades all eight local agent processes from v1 to v2, then
attempts an unhealthy release. Only the canary is scheduled for that failed
activation. The controller restores the previous executable and verifies its
exact digest and version-specific health response. A final independent
preflight checks that every node is still on healthy v2. This measures one
local run, not eight independent machines or production performance.

## Watch the controller

```bash
python scripts/lab.py up --nodes 8 --releases
```

Open http://127.0.0.1:18787/. In a second terminal from the same checkout and
venv, substitute the private state directory printed by this launcher:

```bash
STATE=/tmp/fleet-lab-REPLACE_ME
python -m fleet.cli --state "$STATE" status
# Wait for initial inventory jobs to finish before starting a rollout.
python -m fleet.cli --state "$STATE" rollout --target v2 --nodes node-01 node-02 node-03 node-04 node-05 node-06 node-07 node-08
# Wait until succeeded before trying the failing candidate.
python -m fleet.cli --state "$STATE" rollout --target bad --nodes node-01 node-02 node-03 node-04 node-05 node-06 node-07 node-08
```

The first node is the canary. Subsequent waves contain at most two nodes.
Preflight must confirm a healthy supported baseline on every selected node.
An active rollout reserves the selected nodes and rejects competing rollouts.
Each state transition and queued task is committed atomically with audit
records. On any failed wave, stop expansion and restore all nodes scheduled
for activation (including the failed node). Verify the baseline digest, not
just process startup. `rollback_failed` means manual attention is required;
never interpret it as recovery. An offline queued task has a bounded wait.
Running attempts use the existing lease/fencing policy.

The dashboard is read-only and displays actual controller records. The
operator CLI retains the certificate. `Ctrl+C` cleans the local lab.

## Limits

The manifest is trusted local content, not publisher authentication. There is
no privileged OS package install, downloaded payload, remote executable
upload, OS service modification, automatic promotion outside the explicit
operator request, or production multi-host test. The state machine survives
store reopening; full agent restart/host reboot reconciliation is not yet
supported (workers are disposable and begin at v1). The controller trusts
authenticated worker reports; it cannot attest remote bytes. A process pause
can outlive a lease, so fencing only protects database results, not arbitrary
external side effects. The private worker executes bounded fixed actions;
more general installation requires stronger execution fencing and persistence.


## v0.15.0 scoped change targets

The same persisted rollout state machine accepts one to eight distinct opted-in nodes, with the first node as canary. `v1` is now a valid explicit target for a downgrade, and `v2` for an upgrade. The additional `config_standard`, `config_responsive`, and `config_conservative` targets operate only on the dedicated demo HTTP service and require both demo and deployment opt-in. Configuration baseline and activation jobs verify actual runtime settings, health and canonical settings SHA-256. On failed verification, restore the per-node baseline profile for every touched node and check its exact digest. Direct operator submission of configuration apply jobs is refused. See [interactive console guide](EXPERIENCE.md) for approved work orders and settings. No OS packages or arbitrary application files are accepted.

## v0.17 package targets

The existing controller reserves selected agents and supports the fixed targets
`package_v1`, `package_v2`, `package_bad`, `package_absent` for explicit package-
enabled lab agents only. Preflight records `package_probe`; internal
`package_apply_*` jobs invoke dpkg in the private alternate root. The controller
checks the fixed package identity, exact Debian version and expected payload
hash; removal verifies absence. Failure stops expansion and restores each
touched node's prior state (including absence). See [package lab](PACKAGES.md).
