<div align="center">

# FleetOps

### One control plane. Four real Linux agents. A complete operator experience.

**Discover machines, approve changes, recover from failures and investigate integrity deviations — without losing track of what actually happened.**

[![Verification](https://github.com/Mishkaaass/fleet-management-platform/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Mishkaaass/fleet-management-platform/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-14775f?style=flat-square)](LICENSE)
[![Release status](https://img.shields.io/github/v/release/Mishkaaass/fleet-management-platform?style=flat-square&include_prereleases)](https://github.com/Mishkaaass/fleet-management-platform/releases)

<sub><strong>Control plane & agents</strong></sub>

[![Python](https://img.shields.io/badge/Python-3776AB?style=flat&logo=python&logoColor=white)](fleet/)
[![Go](https://img.shields.io/badge/Go-00ADD8?style=flat&logo=go&logoColor=white)](cmd/fleet-node/)
[![gRPC](https://img.shields.io/badge/gRPC-007A78?style=flat)](proto/fleet.proto)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat&logo=postgresql&logoColor=white)](docs/POSTGRES.md)
[![SQLite](https://img.shields.io/badge/SQLite-003B57?style=flat&logo=sqlite&logoColor=white)](fleet/store.py)

<sub><strong>Runtime, delivery & security</strong></sub>

[![Linux](https://img.shields.io/badge/Linux-FCC624?style=flat&logo=linux&logoColor=black)](#quick-start)
[![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat&logo=docker&logoColor=white)](docs/CLUSTER.md)
[![Mutual TLS](https://img.shields.io/badge/mTLS-Identity%20bound-14775f?style=flat)](SECURITY.md)
[![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-2088FF?style=flat&logo=githubactions&logoColor=white)](.github/workflows/ci.yml)
[![Trivy](https://img.shields.io/badge/Trivy-Image%20scanning-1904DA?style=flat)](scripts/scan.py)
[![CycloneDX](https://img.shields.io/badge/CycloneDX-SBOM-2756A3?style=flat)](docs/RELEASE.md)

[**Run FleetOps**](#quick-start) · [**First operator shift**](#your-first-operator-shift) · [**Architecture**](#system-architecture) · [**Verify everything**](#verify-it-yourself) · [**Troubleshooting**](#troubleshooting)

</div>

---

## The problem FleetOps solves

Managing a fleet through individual SSH sessions makes it difficult to know which machines are healthy, which software version is actually active, whether a change affected the intended targets, and whether a failed deployment was truly recovered.

FleetOps brings these questions into a single authenticated control plane. The project is built around the idea that **an operation is not complete just because a command exited successfully**. Measure the before-state, approve the scope, execute the change, and verify the resulting state independently.

| Discover | Change | Recover | Investigate |
| --- | --- | --- | --- |
| Actual inventory, disk, health and package observations | Scoped approvals, canaries, waves and configuration drift | Real service disruption, bounded remediation and exact rollback | Integrity, permissions, audit evidence and safe restoration |

> [!IMPORTANT]
> **Local engineering lab, not a production fleet service.** Every exercise targets a dedicated synthetic worker, release, package or integrity fixture. Keep the private browser session on loopback. Do not enroll production machines or expose the interface publicly. Stable release is gated by exact-source owner review and all CI checks; inspect [current verification](https://github.com/Mishkaaass/fleet-management-platform/actions) and [release-blocking remediation](https://github.com/Mishkaaass/fleet-management-platform/pull/1) before treating any candidate as released.

## Quick start

### 1 · Choose your environment

| Environment | Recommended setup |
| --- | --- |
| Linux | Native Ubuntu/Debian development host. Recommended and owner-tested path. |
| macOS | A local Linux virtual machine, with its browser and terminal inside the guest. Native macOS launch is not supported. |
| Windows | A local Linux virtual machine is the straightforward option. WSL2 is an alternative only if it provides the required Linux tools and local rootful Docker daemon; this path has not been acceptance-tested. |

For a Linux guest, provision sufficient disk and memory and follow the Linux commands below inside it. The Docker launcher requires a local rootful engine without user-namespace remapping. Docker Desktop on the host alone is not the supported engine. No cloud account or paid service is required.

**Requirements:** Git, Python 3.11–3.14 with venv, OpenSSL, Bash, and a browser. The recommended Docker mode also needs Docker Engine and Compose v2. Allow at least 8 GiB free disk, approximately 3 GiB available memory plus build headroom, and network access for the initial dependencies and images.

<details>
<summary><strong>Prepare a Debian/Ubuntu development machine</strong></summary>

Install missing prerequisites using your approved package manager. For example, on your own development machine:

```bash
sudo apt-get update
sudo apt-get install git python3 python3-venv openssl
```

Use the official Docker Engine installation instructions for your distribution; do not change permissions on the Docker socket or run the entire app as root.

```bash
python3 --version
openssl version
docker version
docker compose version
```

If local Docker access is explicitly authorized through sudo, the checks can be run with sudo and the launcher has a dedicated flag for that access path.

</details>

### 2 · Clone and launch the full experience

```bash
git clone https://github.com/Mishkaaass/fleet-management-platform.git
cd fleet-management-platform
bash scripts/start-experience.sh --nodes 4 --docker
```

If your machine uses sudo for authorized Docker operations:

```bash
bash scripts/start-experience.sh --nodes 4 --docker --linux-sudo
```

The launcher creates an isolated Compose project, fresh TLS identities, a PostgreSQL database, a controller and four individually scoped agent containers. It waits until all expected agents are online. Initial builds download dependencies; no global package installation is performed by the launcher.

### 3 · Open the private console

Open the **complete local URL** printed in the terminal, including its private session fragment. Keep that terminal open. The console opens at **Start here**; no additional account or login service is required.

- Select the recommended first step and follow the instructions shown on the operation page.
- Inspect the measured result. **Next** advances after verification; **Previous step** returns one step.
- **All steps** allows direct navigation. **Start over** returns to step 1 without clearing the machines, audit trail or verified results.
- **Explore the console** leaves the guide. Reopen **Start here** to resume.
- Stop the lab with **Ctrl+C** in its launcher terminal. Normal cleanup removes only its containers and networks, retaining volumes, images and private evidence.

Never share the complete session URL, the private `.lab` directory, credentials or raw evidence.

### Lightweight mode · no Docker

For a native Linux process lab, install Go 1.23+ and Debian package tools (`dpkg`, `dpkg-deb`, `dpkg-query`) as well as the Python prerequisites. Then run:

```bash
bash scripts/start-experience.sh --nodes 2
```

This mode runs real Linux processes and persists jobs in SQLite. It is useful for slower laptops and for examining the protocol; Docker mode provides separate container namespaces and PostgreSQL. Both modes support 2–8 agents, subject to resource and capability checks.

## Your first operator shift

<div align="center">

**15 guided workflows · actual controller results · English / Hebrew console**

</div>

```mermaid
flowchart LR
    A["01 · Discover & diagnose"] --> B["02 · Control changes & recover"]
    B --> C["03 · Maintain packages"]
    C --> D["04 · Investigate security"]
    D --> E["Review verified evidence"]
```

| Chapter | What to do | What proves success |
| --- | --- | --- |
| Discover & diagnose | Open Fleet, inspect a node, run a terminal diagnostic and a scoped runbook. | Measured inventory, health and persisted job IDs for the chosen nodes. |
| Control changes & recover | Approve a one-node pilot, converge fleet drift, change configuration, test a bad release and recover a failed service. | Canary result, verified waves, unchanged unselected machines and exact rollback. |
| Maintain packages | Install the teaching package, upgrade the fleet, observe or cancel a delayed start, test a broken package and remove it. | Actual private dpkg registrations and payload digests, before/after evidence. |
| Investigate security | Audit all nodes, approve a harmless integrity deviation on one node, inspect the findings and restore the fixture. | Measured hashes and modes, separate process controls, independent readback and restored state. |

### Follow one failed deployment

1. In **Work orders**, prepare a software change using the intentionally unhealthy catalog release.
2. Select the intended nodes and one canary. Read the measured baseline and approve.
3. The controller verifies the canary before allowing the next wave. Its unhealthy result blocks expansion.
4. Inspect the rollback and compare the previous and restored artifact digests.
5. Open **Live activity** to review the original events. Replay is read-only and does not repeat work.

```mermaid
flowchart TD
    A[Select targets] --> B[Measure baseline]
    B --> C{Operator approves?}
    C -->|Reject| D[No mutation]
    C -->|Approve| E[Recheck baseline]
    E --> F[Activate canary]
    F --> G{Health and identity verified?}
    G -->|Yes| H[Bounded waves]
    H --> I[Verify final state]
    G -->|No| J[Stop expansion]
    J --> K[Restore exact prior artifact]
    K --> L[Verify restored state]
```

### Independent machine inspection

Open a second terminal **in the same running Docker checkout**:

```bash
.venv/bin/python scripts/connect-node.py node-04
```

For an explicit local, nonroot container shell:

```bash
.venv/bin/python scripts/connect-node.py node-04 --shell
```

Append `--linux-sudo` only when necessary. Use an actual enrolled node ID (node-02 in a two-node lab). The browser Terminal runs a fixed command catalog; it is not an unrestricted remote shell. The separate local helper verifies the container identity, ownership and isolation settings before connecting.

[Detailed operator walkthrough](docs/REVIEW.md) · [Package exercise](docs/PACKAGES.md) · [Security investigation](docs/SECURITY_LAB.md)

## System architecture

```mermaid
flowchart TB
    subgraph Host["Trusted local Linux host"]
        U["Browser · CLI · Guided console"]
        O["Operator client"]
        U -->|Loopback HTTP / session| O
        subgraph Control["Control plane"]
            C["Python controller"]
            DB[("PostgreSQL / SQLite")]
            C <-->|Transactions · jobs · audit| DB
        end
        O -->|mTLS gRPC| C
        subgraph Fleet["Isolated lab fleet"]
            N1["Node 01"]
            N2["Node 02"]
            N3["Node 03"]
            N4["Node 04"]
            N1 --- W1["Go helper / worker"]
            N2 --- W2["Go helper / worker"]
            N3 --- W3["Go helper / worker"]
            N4 --- W4["Go helper / worker"]
        end
        C <-->|Authenticated jobs / observations| N1
        C <-->|Authenticated jobs / observations| N2
        C <-->|Authenticated jobs / observations| N3
        C <-->|Authenticated jobs / observations| N4
    end
```

The process mode uses SQLite and local agents; the Compose mode uses PostgreSQL, distinct agent containers, dedicated internal networks and persistent per-agent volumes. The controller is the only service with a published loopback port.

### Why each technology exists

| Technology | Responsibility |
| --- | --- |
| Python | Orchestrate bounded actions, job leases, rollout policies, verification and the operator API. |
| Go | Collect Linux machine inventory and compile real versioned synthetic service artifacts. |
| gRPC + mTLS | Authenticate controller/operator/agent communication and bind node identity to its certificate. |
| PostgreSQL / SQLite | Store jobs, idempotency keys, health observations and transactional audit state. |
| HTML, CSS, JavaScript | A responsive operator workspace with guided steps, scoped change approval and real event replay. |
| Docker Compose | Isolate a reproducible local fleet with explicit resources, network boundaries and per-node state. |
| GitHub Actions + Trivy + CycloneDX | Repeated integration tests, blocking vulnerability gates, source secret checks and software inventory. |

### Reliability contract

Jobs use **bounded at-least-once delivery**, fenced attempts and persistent idempotency — not exactly-once transport. Expired leases can be retried; stale completions are rejected. Reusing an identical request ID returns the existing job; conflicting reuse fails. Recovery is rate-limited, scoped to the demo worker and verified with a fresh probe. Stored observations can become stale; unknown is not healthy.

[Protocol](proto/fleet.proto) · [Controller](fleet/server.py) · [State store](fleet/store.py) · [Rollout policy](docs/ROLLOUT.md) · [Reliability](docs/RELIABILITY.md)

## Engineering evidence

The following are historical owner-run measurements, not production benchmarks or a claim that later source revisions have passed.

| Four-agent PostgreSQL run · 17 Dec 2026 | Observed |
| --- | ---: |
| Online agents, freshly probed | 4 / 4 |
| Successful fleet acceptance jobs | 46 |
| Intentionally failed job | 1 |
| Healthy rollout (waves 1 / 2 / 1) | 1.389 s |
| Failed canary rollback, exact digest restored | 3.173 s |
| Mean detection-to-resolution across agents | 644 ms |

The owner also verified direct Chrome-to-PostgreSQL communication, scoped Docker diagnostics, guide navigation, per-node histories, change approvals and the private package lifecycle. Subsequent readback corrections were required before successful local publication. See [historical acceptance](docs/ACCEPTANCE.md), [current Actions](https://github.com/Mishkaaass/fleet-management-platform/actions), and [release gates](docs/RELEASE.md) for revision-specific status.

## Verify it yourself

Stop any active Fleet session first. For the full local test suite, install the native Go toolchain, make, Node.js, Git, Python with venv, OpenSSL and a compatible browser.

```bash
bash scripts/review.sh --docker
```

Use `--linux-sudo` if needed. The lighter process suite is `bash scripts/review.sh`. To use an existing Chrome installation:

```bash
bash scripts/review.sh --docker --browser-executable /usr/bin/google-chrome
```

Add `--linux-sudo` to that command when required. Each review includes actual four-agent acceptance and direct browser tests. It does not silently fall back to indirect browser testing.

| CI gate | What is required |
| --- | --- |
| Source & protocol | Tracked publication boundary, Python tests, Go vet/race and syntax checks |
| Process reference | Real agents, persistence, fault handling, offline rejoin and rollout |
| Browser process reference | Direct Chromium acceptance on SQLite |
| Supply chain | Blocking secret and dependency vulnerability scans |
| Container reference | Exact runtime image scans, SBOMs, PostgreSQL persistence and full direct browser acceptance |

All five jobs must pass for the **exact remote main commit**, and a matching four-node PostgreSQL owner review must exist, before the stable release gate allows publication. A failed or interrupted test does not count as success. The gate attaches verified image identities and SBOMs, not private logs or database state.

[CI workflow](.github/workflows/ci.yml) · [Release procedure](docs/RELEASE.md)

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Docker permission error | Verify authorized local engine access. Use `--linux-sudo` when needed; never chmod the Docker socket. |
| Another Fleet lab is running | Return to its original terminal and stop it with Ctrl+C. The launcher deliberately refuses to stop unrelated sessions. |
| Not enough memory or disk | Close other local workloads, free space deliberately, or start with two process-mode agents. Do not globally prune Docker. |
| Startup failed or a node is missing | Read the exact project's private `container-status.log` and `container-tail.log` under `.lab`. Do not publish these raw logs. |
| Browser install fails | Select your installed compatible Chrome/Chromium using `--browser-executable`; Ubuntu 26.04 may require an existing browser. |
| Security gate fails | Inspect the failing image and full vulnerability report. Upgrade/remediate and rerun CI; do not ignore a finding just to publish. |

For cleanup after an interrupted Docker session, use the actual project ID printed at launch. Preview first, then apply:

```bash
.venv/bin/python scripts/cleanup.py fleet-cluster-123456abcdef --linux-sudo
.venv/bin/python scripts/cleanup.py fleet-cluster-123456abcdef --linux-sudo --apply
```

Replace the example ID; omit sudo if unnecessary. The helper refuses running projects and never removes their volumes or images. See [container guide](docs/CLUSTER.md).

## Security & boundaries

- Certificate-bound identity, fixed actions, loopback session authorization, origin checks, bounded inputs and transactional job records.
- Nonroot controller/agents, dropped capabilities, read-only container root filesystems, dedicated private state and no Docker socket mount.
- Explicit scope and approval, measured baseline, verified canary and exact rollback.
- Integrity observations read fixed files and selected process controls. The exercise modifies only a private non-executable policy fixture; it does not attack or weaken the host.
- Package operations use a trusted data-only package in a private alternate dpkg root. They are not OS patch management.
- No arbitrary remote commands, production enrollment, physical reboot, multi-tenant RBAC, certificate rotation, durable scheduler, HA or EDR claims. Ansible/systemd examples require independent deployment validation.

Read the [security model](SECURITY.md) before extending the lab. Vulnerability scans do not prove the absence of vulnerabilities; the current release status remains authoritative.

## Repository map

| Path | Contents |
| --- | --- |
| [fleet/](fleet/) | Controller, protocol clients, agent, UI, state machine, health and security lab |
| [cmd/fleet-node/](cmd/fleet-node/) | Native Linux helper and versioned synthetic worker |
| [proto/](proto/) | gRPC service contract |
| [deploy/](deploy/) | Container builds, database initialization and systemd staging example |
| [scripts/](scripts/) | Launchers, acceptance, local node inspection, cleanup and release gates |
| [tests/](tests/) | Policy, reliability, security, persistence and protocol tests |
| [docs/](docs/) | Engineering guides, limitations, acceptance evidence and history |

---

<div align="center">

**Built by [Moshe Bogo](https://github.com/Mishkaaass) · Independent software & operations engineering project**

[MIT License](LICENSE) · [Engineering portfolio](https://github.com/Mishkaaass)

</div>
