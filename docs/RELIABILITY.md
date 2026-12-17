# Phase 4 — health-based remediation and bounded measurement

The dedicated demo worker is not a production service. Monitoring is opt-in;
only node-01 in this fresh lab is enabled. All other agents remain read-only
for inventory/disk (and explicitly enabled synthetic release tasks). No new
public listeners, arbitrary actions or operating-system service changes.

## Try the real recovery path

```bash
make test
python scripts/lab.py monitor-demo --nodes 4
python scripts/lab.py benchmark --nodes 8
```

The first drill starts a real HTTP worker on a private Unix socket, submits the
existing controlled fault job, and checks that the worker actually stopped.
Unlike the phase-1 completion-triggered rule, this opt-in path only requests
recovery after two consecutive unhealthy heartbeat observations. It waits for
two fresh healthy observations before resolving an incident. An additional
explicit probe and the live HTTP `/metrics` endpoint are verified. The audit
must contain incident-opened, recovery-requested and resolved records, and no
legacy completion-triggered recovery record.

The benchmark submits 3 read-only jobs per node using 4 client threads. It
reports wall-clock submission-through-observation rate, nearest-rank p50/p95
execution durations, p95 queue wait and p95 server-side end-to-end duration.
The wall time excludes setup/compilation and includes polling. This is a
24-job smoke benchmark at eight agents, not maximum throughput, a sustained
load test, a latency SLO or a physical multi-host benchmark. Repeat runs on
the same hardware and record versions before comparing results.

## Docker / PostgreSQL candidate

Stop the previous interactive lab with Ctrl+C in its own terminal. In a fresh
phase-4 checkout with the same authorized Docker access:

```bash
sudo -v
python scripts/cluster.py monitor-demo --nodes 4 --linux-sudo
python scripts/cluster.py benchmark --nodes 8 --linux-sudo
python scripts/cluster.py up --nodes 8 --monitor --linux-sudo
```

Omit `--linux-sudo` if the local trusted Docker engine is accessible without
sudo. Each command creates a new project; test commands remove only their own containers and networks in v0.5, preserving their volumes, images and private evidence. Use the same
cluster safety instructions in [CLUSTER.md](CLUSTER.md). The new Docker
and PostgreSQL monitor/benchmark paths have not been runtime-tested in the
artifact build environment. The owner successfully ran phase 3 and the phase-4 two-agent health drill on Docker and PostgreSQL. The v0.5 cleanup and scan paths still require runtime acceptance.

## Explore the live dashboard

For a process-only lab, run `python scripts/lab.py up --nodes 8 --monitor --releases`.
Open http://127.0.0.1:18787/ (container lab: http://127.0.0.1:18788/).
In another terminal from the same checkout, use the exact private state path
printed by the launcher. Never publish it or its keys.

```bash
python -m fleet.cli --state STATE submit --node node-01 --action demo_fail
```

Observe the incident, one recovery job, the fresh healthy observations and
resolution. A stopped agent instead becomes offline after five seconds;
its last health observation becomes unknown, not healthy or confirmed failed.
The UI is read-only. Audit events and monitor state are persisted in the
controller DB. The local process lab removes its disposable database on exit;
the cluster keeps its private database volume. There is no external alert
notification, Prometheus server, Grafana server or trace exporter in this phase.

The dashboard's loopback `/metrics` endpoint emits Prometheus text exposition
format. Use `curl --fail http://127.0.0.1:18788/metrics` for the cluster. It
reports aggregate node/job counts, open demo incidents, stale monitor counts
and recent successful job sample count/p95 (only among the last 50 jobs).
An absent p95 means no usable samples. No node IDs, job IDs or credentials
are exported through metrics. The snapshot endpoint still has detailed local
records. A controller outage returns HTTP 503 rather than false healthy data.

## Failure and policy boundaries

- Two failures open an incident; two fresh healthy probes resolve it. Reports
  separated by at least five seconds reset the consecutive-sample counter.
- At most two automatic recovery *job submissions* per incident, with at least
  two seconds between retries, and at most two in each anchored 60-second
  window. These are fixed-window limits, not sliding-window limits. The job
  lease policy can retry a single job up to three times on lost acknowledgment;
  the action is deliberately idempotent. The monitor budget and incident survive
  reopening the database. After the per-incident cap, it needs attention until
  verified healthy observations resolve the incident; there is no infinite loop.
- Manual pending work and an active rollout can defer recovery. No recovery
  is initiated on an offline agent. Health is agent-reported, not attestation.
- No monitor samples are sent by default; the older demo opt-in retains its
  original fault-completion-triggered behavior for compatibility. Use the new
  `--monitor` flag to exercise the bounded health policy. It is not a policy
  for arbitrary systemd services or production software.
- There is no autonomous remediation for the host itself. No package-manager,
  root, shell command, arbitrary path or external target has been added.

## Evidence

[Monitor reference run](monitor-reference-run.json) and [benchmark reference
run](benchmark-reference-run.json) are observed SQLite runs with Go 1.23.2 and
Python 3.13.5 on one Linux host. The 34 Python tests, Go vet/race tests, live
metrics HTTP check, dashboard JS syntax and original two-agent demo passed.
The longer phase-4 restart regression was interrupted in the creation
environment; rerun it before final acceptance. Browser rendering, GitHub Actions and fresh dependency/image scans remain unverified. See owner-reported Docker/PostgreSQL evidence in ACCEPTANCE.md.
