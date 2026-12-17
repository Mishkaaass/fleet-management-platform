# FleetOps: reviewer walkthrough

Use the private local session printed by `bash scripts/start-experience.sh`.
The default two agents run real tasks; use four if you want additional waves.
For PostgreSQL, append `--docker` (and `--linux-sudo` only if required).
All experiments operate on the synthetic lab, not an employer's machines.

## A practical walkthrough

The console opens at **Start here**. Choose the recommended step to review the initial fleet discovery; the guide remains visible when you navigate to the target screen. Follow its exact instructions and inspect real results, then choose **Next**. **Explore the console** leaves the guided path, and **Start here** resumes from the current session’s recorded milestones. Up to fifteen workflows are available. A preselected plan is not a submitted or approved change. A click alone never completes a milestone. The guide is scoped to the current private session; job/trace history is bounded.

| Step | Operator action | Evidence to inspect |
| --- | --- | --- |
| 1. Discover | Wait for discovery, then Fleet > any node > Inspect machine | Actual Linux inventory, disk, release digest, live service profile and health, each linked to a persisted job |
| 1a. Connect | Fleet > select machine > Open terminal > choose `uname -srmo`, `df -h /`, package inventory or managed processes > Run | Real output from the selected agent; job ID and execution path. Copy the local Docker shell command if needed. |
| 1b. Run a group check | Runbooks > choose System diagnostics, Package inventory or Service audit > select nodes > Run | Independent result/job ID per requested check and node, package counts and measured versions, exported JSON |
| 2. Pilot an update | Work orders > Software > v2 > choose only node-02 (or node-02 and node-03) > collect evidence > approve | Before/after measurements, approved scope, actual canary, unselected identities unchanged |
| 3. Converge the fleet | Fleet > choose desired v2 > Plan correction > approve | Only measured mismatches selected; verify all enrolled nodes have v2 |
| 4. Manage configuration | Work orders > Configuration > responsive > choose last node > approve | Read/write timeout changed from 2000 to 1000 ms; other profiles unchanged; actual readback and digest |
| 5. Restore configuration | Fleet > desired standard > Plan correction > approve | Restored standard settings; release identities unchanged |
| 6. Downgrade or reject | Plan software v1 on one node; reject once, then prepare and approve | No mutation on rejection; a new verified downgrade on the approved node |
| 7. Contain a failure | Work orders > Software > bad > select all, pick a canary > approve | Failed activation limited to canary; exact prior artifact digest restored |
| 8. Repair automatically | Work orders > Incident drill > any node > approve | Selected service stops; monitor creates scoped recovery; final probe verifies health |
| 9. Avoid duplicate work | Jobs > Test duplicate request, with checkpoint | Same request returns same job; one recorded attempt in this drill |
| 10. Inspect directly | Fleet > node > machine observations; optional local container inspection command | Real agent diagnostics and artifact hash; local nonroot Docker shell is explicit, not arbitrary browser shell |
| 11. Explain the system | Live activity > select a recorded run and event | Original timestamps, request/job/node IDs and controller result; replay never issues jobs |

Do not infer that every host service is healthy from a heartbeat. The dedicated
worker on every interactive lab node is monitored, and the release catalog has a separate version
probe. Targeted browser fault exercises can select any enrolled lab node. The original global drill still uses node-01. Unknown is a genuine state, not fabricated downtime. Resource figures
reflect what the agent sees inside its environment, not separate physical servers.

## Package maintenance shift (v0.17)

| Step | Action | Evidence |
| --- | --- | --- |
| Install pilot | Work orders > Debian packages > 1.0-1 > one node > approve | Only that node has the real dpkg registration and payload |
| Upgrade fleet | Select 2.0-1, all nodes, 10-second maintenance start | No mutation before the delay; canary and waves; all selected packages verified |
| Cancel scheduled start | Prepare any package change, choose 30 seconds, approve, then cancel before start | Only read-only jobs, no rollout started |
| Failed upgrade | Select 3.0-1, choose a canary, approve | Actual invalid payload, failed verification, exact previous package restored |
| Decommission | Remove package across the selected scope | Package database and payload both report absence |

See [package isolation](PACKAGES.md) for an independent shell check. These
exercises do not install host packages or reboot machines.

## Reproduce independently

Close the running console with Ctrl+C first. Then run:

```bash
bash scripts/review.sh
```

For Docker/PostgreSQL with explicitly authorized sudo access:

```bash
bash scripts/review.sh --docker --linux-sudo
```

The review runs Go vet/race, the Python suite and a direct Chromium session against
real agents, plus full-fleet acceptance in a separate four-node lab. It never prunes Docker. Go, Python with venv,
OpenSSL, make, Node.js, Git and compatible browser system libraries must be available. The script prefers an existing Chrome or Chromium when available. To select
a specific compatible browser, add `--browser-executable /usr/bin/chromium`.
Ubuntu 26.04 users with Google Chrome can pass
`--browser-executable "$(command -v google-chrome)"`; the owner verified this
path with PostgreSQL on v0.12.0.
If browser dependencies are missing, install them through your organization's
approved process. The reviewer script will fail rather than silently switch to
an indirect test.

The release gates additionally include actual GitHub CI, Trivy scans, exact-image
SBOM generation and persistence tests. See [acceptance](ACCEPTANCE.md).

## Defensive security shift (v1.0.0-rc.2)

Open **Security center**, audit all nodes, select node-04 (or the last node), prepare the integrity drill, review the measurements and approve. Review the actual digest and permission findings, export JSON evidence, and use **Prepare restore fixture** to restore the private file. Verify the fresh result and unchanged observations on the other nodes. The guide marks the three security milestones only after real controller verification. See [security lab](SECURITY_LAB.md). This exercise is not malware, exploitation, unrestricted scanning or a claim of compromise detection.
