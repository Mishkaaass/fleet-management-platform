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
> **Local engineering lab, not a production fleet service.** Every exercise targets a dedicated synthetic worker, release, package or integrity fixture. Keep the private browser session on loopback. Do not enroll production machines or expose the interface publicly. Stable release is gated by exact-source owner review and all CI checks; inspect [current verification](https://github.com/Mishkaaass/fleet-management-platform/actions) and the [runtime security review](https://github.com/Mishkaaass/fleet-management-platform/pull/1) before treating any candidate as released.

## Quick start

<div align="center">

| Linux | macOS | Windows |
| :---: | :---: | :---: |
| [**Native Linux →**](#linux) | [**Linux VM →**](#macos) | [**WSL2 or Linux VM →**](#windows) |
| Recommended · acceptance-tested | Linux guest required | Linux guest required |

</div>

Choose one installation path below. FleetOps runs real Linux diagnostics and uses Linux process and filesystem controls; the launcher deliberately refuses native macOS or Windows. The reference environment is native Linux on x86-64, with a local rootful Docker Engine. The macOS and Windows recipes are compatibility instructions, not claims of native support or completed cross-platform acceptance.

| Mode | What runs | Requirements |
| --- | --- | --- |
| Full experience (recommended) | Four agents, controller, PostgreSQL, complete guided console | Linux, Git, Python 3.11–3.14 + venv, OpenSSL, Bash, Docker Engine + Compose v2, browser |
| Lightweight experience | Two Linux processes, controller, SQLite, guided console | Linux, Git, Python 3.11–3.14 + venv, OpenSSL, Bash, Go 1.23+, Debian package tools, browser |

Allow at least 8 GiB of free disk and approximately 3 GiB of available memory plus build headroom in the reference Docker environment. For a VM, 4 vCPUs, 8 GiB RAM and a 40 GiB virtual disk are reasonable starting allocations if your host can spare them. Initial dependency and image downloads require internet access. No cloud account, API key, paid service or production machine is needed.

### Linux

**Step 1 — Prepare a local development machine.** On Ubuntu/Debian, install missing tools:

```bash
sudo apt-get update
sudo apt-get install -y git python3 python3-venv openssl
```

Install Docker Engine and its Compose v2 plugin if they are not already available. Follow the [official Ubuntu instructions](https://docs.docker.com/engine/install/ubuntu/) or [Debian instructions](https://docs.docker.com/engine/install/debian/) for your distribution and release. Use the official local rootful engine; do not use a remote context, rootless Docker, or user-namespace remapping for this lab.

Verify the prerequisites:

```bash
python3 --version
openssl version
docker version
docker compose version
```

If only the Docker checks report a permissions error and your account has approved sudo access, use `sudo docker version` and `sudo docker compose version` instead. Never make the Docker socket world-writable.

**Step 2 — Clone and launch.**

```bash
git clone https://github.com/Mishkaaass/fleet-management-platform.git
cd fleet-management-platform
bash scripts/start-experience.sh --nodes 4 --docker
```

If Docker requires sudo, use this launch command **instead**:

```bash
bash scripts/start-experience.sh --nodes 4 --docker --linux-sudo
```

The launcher creates a unique local Compose project, fresh TLS identities, PostgreSQL, the controller and four separately scoped agents. It waits for their enrollment and health observations. Leave the terminal open, then follow [Open the console](#open-the-console).

### macOS

Use a Linux VM. Docker Desktop and Homebrew Python on macOS alone do not satisfy the Linux host checks.

**Step 1 — Create a Linux desktop VM.**

1. Download [UTM for Mac](https://mac.getutm.app/) or use an existing Linux-compatible hypervisor.
2. Download an official [Ubuntu image](https://ubuntu.com/download). Match the guest architecture to your Mac: ARM64 on Apple silicon; AMD64/x86-64 on Intel. Prefer hardware virtualization rather than emulating x86 on Apple silicon.
3. Create a virtualized Linux guest, allocate memory/disk as described above, and complete the Ubuntu installation. Use a desktop image or install a desktop/browser in the guest if using a server image. Keep networking private; ordinary NAT is enough for the downloads.

**Step 2 — In the Ubuntu VM, not in macOS Terminal, prepare the runtime.**

```bash
uname -s
uname -m
sudo apt-get update
sudo apt-get install -y git python3 python3-venv openssl
```

The first command must print `Linux`. Install [Docker Engine + Compose v2 inside Ubuntu](https://docs.docker.com/engine/install/ubuntu/), then verify `sudo docker version` and `sudo docker compose version`.

**Step 3 — Launch and open the browser inside the same VM.**

```bash
git clone https://github.com/Mishkaaass/fleet-management-platform.git
cd fleet-management-platform
bash scripts/start-experience.sh --nodes 4 --docker --linux-sudo
```

Use the private URL printed in the guest terminal, in the guest's browser. This keeps the operator interface on Linux loopback without host port publishing. If resources are constrained, use [Lightweight mode](#lightweight-mode) in the guest. The ARM64 and macOS-hosted VM paths still require independent acceptance; the reference CI is x86-64 Linux.

### Windows

**Option A — WSL2 (convenient, experimental).** Use the [official WSL setup guide](https://learn.microsoft.com/windows/wsl/install). In an administrator PowerShell, on a supported Windows installation:

```powershell
wsl --install -d Ubuntu-24.04
```

Restart Windows if requested, open the Ubuntu terminal from Start, and complete Linux username/password setup. If Ubuntu is already installed, check it is WSL2 using `wsl -l -v` in PowerShell. Use the existing Ubuntu instance rather than reinstalling it.

Run the following **inside Ubuntu**, not PowerShell:

```bash
uname -s
sudo apt-get update
sudo apt-get install -y git python3 python3-venv openssl
```

Install a supported [Go toolchain](https://go.dev/doc/install) (1.23 or newer) inside WSL and verify `go version`. For the initial lightweight run:

```bash
cd ~
git clone https://github.com/Mishkaaass/fleet-management-platform.git
cd fleet-management-platform
bash scripts/start-experience.sh --nodes 2
```

Keep the repo on the Linux filesystem, not under `/mnt/c`. Try opening the printed complete `127.0.0.1` URL in your Windows browser using WSL's normal localhost forwarding. Do not change the URL to a public IP or bind FleetOps to all interfaces. If forwarding or Linux process checks fail, use Option B. WSL2 has not passed the reference acceptance suite.

**Option B — Linux desktop VM (full Docker experience).** Create an Ubuntu Linux VM using a hypervisor available on your Windows machine, such as [Hyper-V on supported editions](https://learn.microsoft.com/windows-server/virtualization/hyper-v/get-started/install-hyper-v) or [VirtualBox](https://www.virtualbox.org/). Allocate memory/disk, install Ubuntu and Docker Engine + Compose inside the guest, and execute the Linux installation steps there. In the guest terminal:

```bash
git clone https://github.com/Mishkaaass/fleet-management-platform.git
cd fleet-management-platform
bash scripts/start-experience.sh --nodes 4 --docker --linux-sudo
```

Open the private URL in the Linux guest browser. Docker Desktop integration with WSL is not the reference configuration; do not weaken engine or interface checks to force it to work.

### Open the console

When initialization finishes, the terminal prints `FleetOps | PRIVATE LOCAL SESSION` followed by an `Open:` URL. Copy the **entire** URL, including the private fragment, into the browser described above. The default page is **Start here**.

| Control | What it does |
| --- | --- |
| Start here | Opens the recommended guided operation |
| Next | Advances through the verified workflow |
| Previous step | Returns to the preceding step |
| All steps | Opens the numbered guide plan |
| Start over | Returns to step 1 without resetting machines or evidence |
| Explore the console | Switches to free exploration |

An outstanding operation or approval must be resolved first. Navigation does not submit or approve changes. Stop the lab with **Ctrl+C** in the original terminal. Normal cleanup removes only that lab's containers and networks; images, volumes and private evidence remain. To start a fresh lab later, run the same launch command again. Never share your private URL or `.lab` contents.

### Lightweight mode

No Docker is required. Install Go 1.23+ using [Go installation instructions](https://go.dev/doc/install) and Debian package tools (`dpkg`, `dpkg-deb`, `dpkg-query`) in the Linux host or guest. From the cloned repository:

```bash
go version
dpkg --version
bash scripts/start-experience.sh --nodes 2
```

This mode runs real Linux processes and persists jobs in SQLite. Both modes support 2–8 nodes subject to local resource and capability checks. Docker mode provides separate container namespaces, persistent node volumes and PostgreSQL.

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

The owner also verified direct Chrome-to-PostgreSQL communication, scoped Docker diagnostics, guide navigation, per-node histories, change approvals and the private package lifecycle. Subsequent readback corrections were required before successful local publication. The [18 Dec 2026 candidate CI run](https://github.com/Mishkaaass/fleet-management-platform/actions/runs/50330303908) passed all five gates, including PostgreSQL, direct browser acceptance, exact-image vulnerability scans and SBOM generation. That evidence applies to its tested revision. See [historical acceptance](docs/ACCEPTANCE.md), [current Actions](https://github.com/Mishkaaass/fleet-management-platform/actions), and [release gates](docs/RELEASE.md) for revision-specific status.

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
