<div align="center">

# FleetOps

### Operate Linux fleets with confidence.

**A locally runnable Linux fleet engineering lab. One control plane, four real Linux agents, measured changes, verified recovery and an auditable operator workflow.**

<a href="https://github.com/Mishkaaass/fleet-management-platform/blob/302a10e8796ef002ec5b721a3c091e524800f8e6/fleetops-overview.png"><img src="https://raw.githubusercontent.com/Mishkaaass/fleet-management-platform/302a10e8796ef002ec5b721a3c091e524800f8e6/fleetops-overview.png" width="100%" alt="Actual FleetOps overview captured in Chromium during the four-node PostgreSQL browser acceptance lab" /></a>

<sub>Actual FleetOps interface · four Linux agents · isolated PostgreSQL-backed CI lab. [Capture provenance](https://github.com/Mishkaaass/fleet-management-platform/tree/302a10e8796ef002ec5b721a3c091e524800f8e6) · [Verified browser run](https://github.com/Mishkaaass/fleet-management-platform/actions/runs/50621794972)</sub>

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

[**Run FleetOps locally**](#quick-start) · [**Explore the operator console**](#your-first-operator-shift) · [**Local architecture**](#system-architecture) · [**Verified evidence**](#engineering-evidence) · [**Troubleshooting**](#troubleshooting) · [**Real-world deployment roadmap**](#from-physical-machines-to-a-production-fleet)

[Stable v1.0.1 release](https://github.com/Mishkaaass/fleet-management-platform/releases/tag/v1.0.1) · [Current CI](https://github.com/Mishkaaass/fleet-management-platform/actions)

</div>

---

## The problem FleetOps solves

Managing a fleet through individual SSH sessions makes it difficult to know which machines are healthy, which software version is actually active, whether a change affected the intended targets, and whether a failed deployment was truly recovered.

FleetOps brings these questions into a single authenticated control plane. The project is built around the idea that **an operation is not complete just because a command exited successfully**. Measure the before-state, approve the scope, execute the change, and verify the resulting state independently.

| Discover | Change | Recover | Investigate |
| --- | --- | --- | --- |
| Actual inventory, disk, health and package observations | Scoped approvals, canaries, waves and configuration drift | Real service disruption, bounded remediation and exact rollback | Integrity, permissions, audit evidence and safe restoration |

> [!IMPORTANT]
> **Local engineering lab, not a production fleet service.** Every exercise targets a dedicated synthetic worker, release, package or integrity fixture. Keep the private browser session on loopback. Do not enroll production machines or expose the interface publicly. The published [v1.0.1 release](https://github.com/Mishkaaass/fleet-management-platform/releases/tag/v1.0.1) passed exact-source owner review and [all five CI checks](https://github.com/Mishkaaass/fleet-management-platform/actions/runs/50623246759). New revisions require their own evidence; see [current verification](https://github.com/Mishkaaass/fleet-management-platform/actions).

**Part 1 — The verified local lab.** Start here: run the released system, explore the operator workflow, and inspect the actual architecture and acceptance evidence. The separate [real-world deployment roadmap](#from-physical-machines-to-a-production-fleet) at the end explains what would be required to move beyond the lab.

## Quick start

**Run locally. No cloud account, API key or paid infrastructure required.**

For the exact reviewed source, clone the [v1.0.1 release](https://github.com/Mishkaaass/fleet-management-platform/releases/tag/v1.0.1) with `git clone --branch v1.0.1 https://github.com/Mishkaaass/fleet-management-platform.git` instead of the default-branch clone shown in the recipes. The launch commands are the same. Choose one operating-system path and expand its instructions.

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

<details>
<summary><strong>🐧 Ubuntu / Debian — full local Docker experience (recommended)</strong></summary>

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

</details>

### macOS

<details>
<summary><strong>🍎 Intel / Apple Silicon — Linux virtual machine</strong></summary>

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

</details>

### Windows

<details>
<summary><strong>🪟 Windows 10 / 11 — WSL2 or Linux virtual machine</strong></summary>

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

</details>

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

FleetOps is designed to be explored, not just viewed. Begin with the guided console, then move through the actual engineering exercises. Every exercise works against dedicated local fixtures; navigation never approves a change for you.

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

<div align="center">

| **96 / 96** | **5 / 5** | **4 / 4** | **15 / 15** |
| :---: | :---: | :---: | :---: |
| Python tests | CI jobs | Healthy agents | Guided milestones |

**[Verified v1.0.0 release](https://github.com/Mishkaaass/fleet-management-platform/releases/tag/v1.0.0)** · [Exact CI run](https://github.com/Mishkaaass/fleet-management-platform/actions/runs/50334864940) · [Reviewed source](https://github.com/Mishkaaass/fleet-management-platform/tree/3de90be9b425ef3904b83be41e4867a7566e0e6e)

</div>

The published v1.0.0 was verified on native Linux with a real four-agent PostgreSQL cluster and direct Chrome browser acceptance. Go vet and race tests passed alongside the Python suite. The owner-run acceptance included eleven browser operations, four scoped console commands, three runbook templates, fifteen guided milestones, package lifecycle, scoped integrity restoration and independent machine readback.

| Four-agent PostgreSQL release review · 18 Dec 2026 | Observed |
| --- | ---: |
| Online agents, freshly probed | 4 / 4 |
| Successful fleet acceptance jobs | 46 |
| Intentionally failed job | 1 |
| Healthy rollout (waves 1 / 2 / 1) | 1.319 s |
| Failed canary rollback, exact digest restored | 2.974 s |
| Mean detection-to-resolution across agents | 658 ms |

These are historical measurements for the reviewed local lab, not production benchmarks or guarantees. The five successful main-branch CI jobs included exact runtime image vulnerability scans, SBOMs, PostgreSQL integration and direct browser acceptance. Neither native macOS/Windows nor physical production fleets were independently accepted.

[Historical acceptance](docs/ACCEPTANCE.md) · [Current Actions](https://github.com/Mishkaaass/fleet-management-platform/actions) · [Release gates](docs/RELEASE.md)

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

## Documentation

| Guide | Use it to |
| --- | --- |
| [Operator walkthrough](docs/REVIEW.md) | Follow the guided console and reproduce the main scenarios. |
| [Container architecture](docs/CLUSTER.md) | Understand local isolation, PostgreSQL and the four-node runtime. |
| [Reliability](docs/RELIABILITY.md) · [Rollouts](docs/ROLLOUT.md) | Inspect bounded delivery, canaries, recovery and exact rollback. |
| [Package lab](docs/PACKAGES.md) · [Security lab](docs/SECURITY_LAB.md) | Exercise dedicated fixtures, permissions and scoped restoration. |
| [Release](docs/RELEASE.md) · [Security policy](SECURITY.md) | Understand what was verified and where the safety boundary lies. |
| [Real-world deployment roadmap](docs/DEPLOYMENT.md#from-physical-machines-to-a-production-fleet) | Optional next step: proposed isolated multi-host pilot and remaining production controls. |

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

## From physical machines to a production fleet

**Part 2 — Real-world deployment roadmap (proposed, not production-certified).**

**What would it take to operate an actual rack of Linux servers, industrial PCs or edge devices with FleetOps?** The local lab demonstrates the control-plane mechanics; a real deployment adds machine provisioning, private connectivity, trusted enrollment and operational ownership.

> [!NOTE]
> The following is a **target production architecture**, not the topology already certified by the release. Today the controller is loopback-only outside the isolated Compose environment. The project does not install itself on remote production hosts. The [physical-to-production guide](docs/DEPLOYMENT.md#from-physical-machines-to-a-production-fleet) explains the distinction and a proposed read-only pilot on dedicated Linux machines.

```mermaid
flowchart LR
    subgraph Rack["Physical fleet / remote Linux VMs"]
        A["Server A<br/>Python agent + Go helper"]
        B["Server B<br/>Python agent + Go helper"]
        E["Edge device<br/>Python agent + Go helper"]
    end
    subgraph Network["Private routed management network"]
        S["Switch / VLAN / VPN<br/>Outbound agent connections"]
    end
    subgraph Control["Management server"]
        C["Fleet controller<br/>gRPC + mutual TLS"]
        D[("PostgreSQL<br/>jobs · observations · audit")]
        C <--> D
    end
    O["Authorized operator<br/>private operator interface"]
    P["Provisioning / signed packages<br/>PKI / asset registry"]
    A --> S
    B --> S
    E --> S
    S -->|"Target: private TCP 50051"| C
    O -->|"Target: authenticated management access"| C
    P -.->|"Bootstrap · identity · approved artifacts"| A
    P -.-> B
    P -.-> E
```

| Step | Physical / operational layer | FleetOps software layer |
| --- | --- | --- |
| 01 | Rack, power, Ethernet, switch, management VLAN, Linux OS | Administrator provisions a machine; no automatic hardware discovery or PXE is implemented. |
| 02 | Assign unique asset identity and install approved software | Python agent and architecture-specific Go helper; existing Ansible and systemd examples are staging candidates. |
| 03 | Establish private IP reachability, DNS and firewall rules | Agent initiates outbound authenticated gRPC; no incoming agent RPC listener or permanent SSH command channel. |
| 04 | Issue a distinct trusted node certificate | Current certificate identity authorizes that node's Heartbeat, Claim and Complete requests. Production enrollment/rotation/revocation are still required. |
| 05 | Inspect the machine's actual OS | Fixed inventory, disk and diagnostic actions run locally; measured results return to the controller and database. |
| 06 | Approve a bounded change or recover a service | Current lab demonstrates canaries, measured state and rollback on dedicated fixtures; real application/OS changes need separate signed artifacts and reviewed adapters. |
| 07 | Operate continuously | Supervision, backups, access control, monitoring, failure drills and capacity validation are required before a production rollout. |

### Follow one real inventory request

```mermaid
sequenceDiagram
    participant O as Operator
    participant C as Python controller
    participant D as State database
    participant A as Node agent
    participant G as Go Linux helper
    A->>C: Heartbeat with mTLS node identity
    O->>C: Submit inventory for node-01
    C->>D: Persist scoped job and request ID
    A->>C: Claim available work
    C-->>A: Job ID and fenced lease token
    A->>G: fleet-node inventory
    G-->>A: CPU, memory, architecture, disk JSON
    A->>C: Complete with result and lease token
    C->>D: Persist verified attempt result and audit event
    O->>C: NodeDetails
    C-->>O: Retained machine-specific measurement
```

The Go helper reads the Linux kernel's local measurements; it is not a simulator. In the container lab these measurements describe the container-visible environment, not independently managed physical servers. A native agent on a dedicated Linux host would observe that host subject to OS permissions.

**[Read the end-to-end deployment guide →](docs/DEPLOYMENT.md#from-physical-machines-to-a-production-fleet)** — network plan, machine preparation, certificate bootstrap, an isolated two-machine read-only pilot, actual CLI commands, systemd staging, failure handling and production acceptance checklist.

---

<div align="center">

**Designed and built by [Moshe Bogo](https://github.com/Mishkaaass).**

*Operate deliberately. Recover safely. Verify the evidence.*

[Stable release](https://github.com/Mishkaaass/fleet-management-platform/releases/tag/v1.0.1) · [CI results](https://github.com/Mishkaaass/fleet-management-platform/actions) · [MIT License](LICENSE) · [Engineering portfolio](https://github.com/Mishkaaass)

</div>
