> Historical development notes retained from v0.11.0. See the root README for current launch and release status.

<div align="center">

# Fleet Management Platform

**Secure orchestration and verified recovery for Linux systems.**

A hands-on engineering platform for understanding how a fleet control plane
coordinates work, tracks node state, survives interrupted execution and verifies
recovery using actual task results rather than simulated status.

Go · Python · gRPC · mTLS · Linux · SQLite · PostgreSQL · Ansible · systemd

[Try the interactive lab](#interactive-operations-center) · [Run the lab](#quick-start) · [Architecture](#architecture) · [Engineering evidence](#engineering-evidence) · [Security](../SECURITY.md)

</div>

## The problem

Managing one Linux machine is straightforward. Managing a fleet requires
knowing which nodes are reachable, coordinating actions without duplicating
work, isolating permissions, recording outcomes and verifying that recovery
actually worked. This project explores those control-plane failure modes in an
independent, safe local lab. No employer code, work inventory or cloud account.

## Interactive Operations Center

**Start here if you are evaluating the project.** FleetOps v0.11.0 is a bilingual
(English/Hebrew) Linux fleet management console. The browser operates the real
controller and enrolled agents through a restricted local session. It displays
observed data, not a fabricated fleet or simulated performance charts.

```bash
# Lightweight local process lab: Linux, Python, OpenSSL, Go
bash scripts/start-experience.sh
# Or use real containers and PostgreSQL:
bash scripts/start-experience.sh --docker --linux-sudo
# Optional: more agents, if local resources permit
bash scripts/start-experience.sh --nodes 4 --docker --linux-sudo
```

Open the **complete private session URL printed in the terminal**. Keep the
launcher open and use Ctrl+C when done. Do not share the session URL. The
default is two agents to keep resource use low. The Docker experience refuses
to launch while another Fleet cluster is running; it does not stop other
projects or prune Docker. If authorization expires during a long interactive
session, cleanup requests a fresh sudo ticket before removing only its own
containers and networks (volumes, images and private evidence are retained).

| Console area | What you can do |
| --- | --- |
| Overview | Six observed KPIs, chronological controller events with live/replay/next controls, searchable node table, lab group summary, rollout waves and recovery evidence |
| Fleet | Select an enrolled node and collect real inventory or disk statistics; inspect its latest jobs and events |
| Jobs | Inspect queue state, request ID, attempts, timings and reported results; test duplicate submission |
| Rollouts | Deploy v2 or a deliberately broken release; inspect canary, waves, affected nodes and exact restored SHA-256 |
| Health & incidents | Stop the dedicated demo worker and observe monitor-triggered recovery |
| Live activity | Inspect committed controller events, replay at reading speed, continue guided checkpoints and export run evidence |
| Architecture | See actual component roles, trust boundaries and Prometheus exposition |

Start in Overview: collect inventory, follow real controller events, or filter and select a node. The Live, Replay and Next controls show recorded events; they do not pause or rerun operations. In Fleet, select a node, run inventory, then inspect the persisted job
and its queued/leased/succeeded events. Next, use Jobs to send a duplicate
request in guided mode. Deploy v2 and then test the bad release from Rollouts.
Finally, trigger the dedicated service fault in Health. No arbitrary shell,
production hosts or user-supplied release files are accepted. The two targeted
read-only operations share the same session limits and authenticated operator
RPC as the five fleet scenarios.

The console distinguishes an online heartbeat from monitored service health,
and last reported version from continuously measured state. Unknown is not a
failure. Resource statistics are observed inside agents sharing one physical
host; they are not independent server capacity. Replay is presentation only;
its original event timestamps remain unchanged. Only inventory and duplicate
request scenarios have an actual bounded checkpoint. Rollout and recovery
policies run normally. See [interactive console guide](EXPERIENCE.md).

## Quick start

**Reference environment:** Linux, Go 1.23+, Python 3.11–3.14 with venv,
OpenSSL and a browser. Initial installation of Python dependencies requires
internet unless compatible wheels are already cached. No Docker, sudo or paid
service is required for the reference demonstration. Use maintained Go/Python
versions; Go 1.23.2 and Python 3.13.5 were used for the initial evidence.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
make test
python scripts/lab.py demo
```

The demo builds the Go helper, creates an ephemeral CA and distinct identities,
starts a real gRPC server and two independent agent processes, executes six
jobs, verifies authorization and demonstrates a real stopped-to-healthy
transition. It cleans its own child processes and disposable local state on exit.

### Live control center

```bash
python scripts/lab.py up
```

Open **http://127.0.0.1:18787/**. Keep the terminal open; Ctrl+C stops this lab.
The UI polls actual task records, audit events and node heartbeats. It does not
fabricate metrics or hold an operator key. Open a second terminal, activate the
same venv and replace `STATE` with the private directory printed by the launcher:

```bash
python -m fleet.cli --state STATE status
python -m fleet.cli --state STATE submit --node node-01 --action demo_health
python -m fleet.cli --state STATE submit --node node-01 --action demo_fail
python -m fleet.cli --state STATE submit --node node-02 --action inventory
```

The deliberate fault stops only the synthetic service started by node-01.
Its explicit recovery policy queues a new recovery job, restarts its child and
checks an actual HTTP health endpoint over a private Unix socket. Node-02 has
no demo disruption enabled. Change `--nodes` from 2 to 8 for additional local
agent processes. These agents run on one host, not independent physical servers.
Dashboard port conflicts fail without stopping an existing service; choose
`--dashboard-port 18788` instead. Local data and generated certificates are
removed on normal demo/interactive shutdown. The standalone store persists to
its configured DB and is tested for reopening; PostgreSQL retains its volume.

## Phase 2 — verified progressive delivery

Three locally built, digest-checked release artifacts exercise a real versioned
HTTP service. Preflight checks every selected node, a single canary gates
subsequent two-node batches, and an unhealthy release stops expansion and
triggers rollback with exact baseline digest verification.

```bash
python scripts/lab.py rollout-demo --nodes 8
python scripts/lab.py up --nodes 8 --releases
```

See [rollout lab and operator commands](ROLLOUT.md). This is scoped to
private synthetic service processes, not OS package upgrades. Release manifests
are local SHA-256 inventories, not signed manifests.

## Phase 3 — isolated Linux containers and persistence

The local restart drill stops a real agent, verifies it becomes offline, queues
work, restarts the controller and agent, and verifies that the same job and
previously installed v2 digest survive. The disposable reference still uses
SQLite and separate processes on one Linux host.

```bash
python scripts/lab.py restart-demo --nodes 4
```

The separate Compose candidate adds one container and volume per agent,
PostgreSQL, isolated networks, and a container-recreation drill. It requires
a local rootful Docker Engine with Compose v2, internet for its first build,
and sufficient memory/disk. It does not reuse an existing project or database.

```bash
python scripts/cluster.py demo --nodes 4
python scripts/cluster.py up --nodes 8
```

On Linux with authorized sudo-only Docker access, run `sudo -v` separately,
then append `--linux-sudo` (never run Python as root). Stop with Ctrl+C. The
candidate now removes only its own containers and networks on normal exit, retaining its volumes, images and private state. Default dashboard port
18788 is distinct from the local process lab. See [cluster guide](CLUSTER.md)
for security boundaries and acceptance status. This is container isolation,
not proof of separate kernels, VMs or physical hosts.

## Phase 4 — self-healing and observability

Opt-in health observations now drive the bounded remediation of the dedicated
synthetic demo service, independently of fault-job completion. The controller
persists incidents, retry budgets and audit events. Fresh probes verify
resolution; offline observations become unknown. The local dashboard exposes
read-only Prometheus-compatible aggregate metrics.

```bash
python scripts/lab.py monitor-demo --nodes 4
python scripts/lab.py benchmark --nodes 8
python scripts/lab.py up --nodes 8 --monitor --releases
```

See [reliability guide](RELIABILITY.md) for container commands, metrics,
policy and limitations. New reference evidence: 34 Python tests, four-agent
health-based recovery and 24/24 successful read-only jobs on eight local
processes. See the [monitor run](monitor-reference-run.json) and
[benchmark run](benchmark-reference-run.json). These are single-run
local measurements, not capacity certification. The owner reported a successful phase-4 two-agent Docker/PostgreSQL remediation drill; see [acceptance record](ACCEPTANCE.md). The original phase-4 browser acceptance was pending. No external alert delivery is configured.

## Phase 5 — release candidate and resource-safe review

**v0.5.0 is a release candidate, not a published stable release.**
The cluster launcher checks memory and disk, limits Compose/build parallelism,
resolves PostgreSQL to a registry digest, and removes its own containers and
networks on normal exit. It retains volumes, images and private evidence,
including a bounded private container log tail. See [safe cleanup](CLUSTER.md)
and [release gates](ACCEPTANCE.md).

```bash
GOMAXPROCS=2 GOFLAGS=-p=2 make test
python scripts/cluster.py monitor-demo --nodes 2 --linux-sudo
```

Omit `--linux-sudo` when authorized local Docker access is available directly.
The workflow checks exact tracked source paths, runs protocol and process tests,
source scans and exact-image Trivy scans before exercising the PostgreSQL
cluster. Only selected synthetic reports and SBOMs are uploaded. No private
state, TLS keys or DB credentials are uploaded. CI results are not claimed
until actual execution.

## Architecture

```mermaid
flowchart LR
  CLI[Operator CLI] -->|mTLS gRPC| C[Python control plane]
  UI[Read-only dashboard or opt-in experience] -->|local operator client over mTLS| C
  C --> DB[(Durable job and audit store)]
  A[Python node agent 01] -->|mTLS heartbeat, claim, complete| C
  B[Python node agent 02] -->|mTLS heartbeat, claim, complete| C
  A -->|fixed argv| G[Go Linux helper]
  B -->|fixed argv| G
  A --> W[Go demo worker / Unix socket]
```

| Layer | Responsibility |
| --- | --- |
| Go | Read Linux CPU/memory/disk inventory; run the isolated demonstration health service. No third-party Go modules. |
| Python | Controller, agent transport, job leasing, audit, recovery rule and orchestration launcher. |
| gRPC | Six explicit versioned RPC methods; protobuf Struct with strict server-side request validation. |
| mTLS | Separate certificate identities for operator, controller and each agent. |
| SQLite / PostgreSQL | Atomic job and audit changes; SQLite reference and owner-reported PostgreSQL container verification. |
| Ansible | Optional staging of a digest-checked, versioned Go artifact to expressly selected lab hosts. |
| systemd | Reviewable non-root agent unit with restart policy and resource/sandbox limits. |

### Task delivery semantics

`queued → running → succeeded / failed`. A lost lease returns to the queue up
to three attempts, then fails terminally. Each attempt has a new fencing token;
a stale or wrong-node completion is rejected. Repeated submissions with an
identical request ID reuse the existing job. A conflicting request ID fails.
Database mutations and audit events commit together. This is bounded
**at-least-once** delivery, not exactly-once execution. Fixed actions are designed
to tolerate retry; the queue is serialized for a small fleet, not optimized for
large-scale throughput. The five-second online threshold is observed heartbeat
freshness, not proof of whole-machine health.

## Engineering evidence

### Phase 3 reference evidence

[Actual local restart drill](restart-reference-run.json): 24 Python tests,
Go vet/race checks and four independent local processes. The controller and
node-01 were stopped and restarted; the pending job and request-id mapping
survived, and the exact installed v2 remained healthy across all four nodes.
The cluster topology checks passed. The owner subsequently reported a successful phase-3 Docker/PostgreSQL drill with four agents, including persistence and rollback. This is owner-reported terminal evidence, not independently witnessed phase-4 acceptance. See [cluster guide](CLUSTER.md).

### Phase 2 reference evidence

[Observed eight-agent rollout](rollout-reference-run.json) — local SQLite,
Go 1.23.2, Python 3.13, eight independent processes on one host. The expanded
Python suite passed 19 tests; Go vet and race tests passed.

| Scenario | Observed result |
| --- | --- |
| Healthy v1 to v2 rollout | 8 nodes; waves 1, 2, 2, 2, 1; 1,245.49 ms |
| Deliberately unhealthy release | Only node-01 scheduled; rolled back in 2,953.67 ms |
| Exact baseline digest restored | PASS |
| Final fresh preflight and verification | All eight nodes healthy on v2 |
| Job outcomes across three rollouts | 41 succeeded; one intentional failure |

These are single-run timings from rollout submission through terminal state,
including local health checks and polling, excluding compilation and startup.
Not load-test percentiles or real multi-host deployment measurements.
The rollout dashboard JavaScript passed a syntax check; browser rendering
was not independently verified. The current GitHub workflow, Ansible and systemd integration paths still require actual execution.


[Machine-readable observed reference run](reference-run.json): initial
Linux development run using two node processes, real gRPC and SQLite.

| Evidence | Result |
| --- | --- |
| Native helper tests | PASS (memory parsing, actual Linux inventory) |
| Python unit/integration tests | 13 PASS in the initial reference run (lease fencing, retry, TLS, role boundary, dashboard HTTP) |
| Independent agent identities | 2 connected |
| Real tasks completed | 6 succeeded |
| Duplicate submission | Same persisted job ID |
| Node attempting operator action | Denied |
| Fault action on demo-disabled node | Denied |
| Actual controlled worker transition | Healthy → stopped → healthy |
| Fault submission to verified recovery | 616.07 ms (single observed run) |
| Worker startup to HTTP health | 51.39 ms (same run) |

A separate [eight-agent run](eight-node-run.json) completed eight Linux inventory jobs across eight distinct local process identities in 425.76 ms (submission to all verified results). These are not eight physical servers.

These timings include local polling/scheduling behavior and are not p95, SLA,
remote-machine performance, or load-test claims. Repeat the demo to measure
your own environment. The dashboard HTTP boundary has been tested. See the acceptance record for
interactive scenario verification and browser status. The included workflow is not claimed as
passing until it actually runs on GitHub.

## Extend the lab

- [PostgreSQL candidate](POSTGRES.md): dedicated local database with generated credentials.
- [Ansible and systemd](DEPLOYMENT.md): staged artifacts and least-privilege service example.
- [Security model and limitations](../SECURITY.md).

## Roadmap toward a deeper fleet platform

1. **Control plane foundation (this candidate):** authenticated agents, durable task state, duplicate submission, leases, audit, real fault/recovery and live read-only view.
2. **Controlled software rollout (phase 2 candidate):** local versioned binaries, digest checking, explicit operator selection, preflight, canary, batches and rollback. Signed release manifests and real Ansible rollout remain future work; durable node-side activation is added in phase 3.
3. **Multi-node Linux lab (phase 3 candidate):** independent containers, persisted releases, per-node credentials and PostgreSQL restart drill. Isolated VMs, certificate lifecycle, PostgreSQL migrations/backup and systemd supervised agents remain future work.
4. **Reliability and observability (phase 4 candidate):** opt-in bounded demo remediation, health/incident states, aggregate metrics and a bounded inventory benchmark. External alert routing, traces, sustained load and multi-host tests remain future work.
5. **Release acceptance:** dependency/image security scans, native integration tests, documentation, real recordings and reproducible acceptance evidence.

The current phase is deliberately smaller than the full production idea. It
has no OS package update pipeline, remote root access, arbitrary service
restart, internet exposure or enterprise production certification. PostgreSQL has owner-reported phase-3 through phase-5 runtime evidence; Ansible and systemd are candidate paths until tested. See [SECURITY.md](../SECURITY.md).

MIT licensed. Built as an independent learning project.
