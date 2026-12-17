<div align="center">

# FleetOps

**A secure, observable control plane for operating Linux fleets.**

[![Fleet verification](https://github.com/Mishkaaass/fleet-management-platform/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Mishkaaass/fleet-management-platform/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/Mishkaaass/fleet-management-platform)](LICENSE)

Go · Python · gRPC · mTLS · PostgreSQL · Docker · Linux

[Quick start](#quick-start) · [Operator walkthrough](#operator-walkthrough) · [Architecture](#architecture) · [Engineering evidence](#engineering-evidence) · [Security](SECURITY.md)

</div>

## The problem

Operating many Linux machines through individual SSH sessions makes routine updates, configuration changes, failure recovery and incident investigation difficult to coordinate and verify. FleetOps brings these operations into one authenticated control plane, with explicit target selection, measured preflight state, durable jobs, controlled deployment waves and independently verified results.

This independent engineering lab demonstrates the actual mechanisms on isolated Linux agents. It is not a dashboard backed by fake data, a production SSH broker, or a claim of enterprise security certification.

## Quick start

**Recommended:** a Linux host with Python 3.11–3.14 and venv, OpenSSL, local rootful Docker Engine, Compose v2 and a browser. Initial dependency and image downloads require internet. Four agents are recommended for the complete operator experience; the launcher checks available resources and rejects concurrent Fleet labs.

```bash
git clone https://github.com/Mishkaaass/fleet-management-platform.git
cd fleet-management-platform
bash scripts/start-experience.sh --nodes 4 --docker
```

If your local Docker permissions explicitly require sudo, append `--linux-sudo` to the last command. Do not run the entire application as root.

Open the complete private loopback URL printed by the launcher. **Start here** is the default page. Follow its first recommended action, inspect the measured result, then select **Next**. Use **Previous step**, **All steps**, **Start over**, or free exploration at any time when no operation or approval is pending. Start over changes only the guide position, not machine state or previously verified results. Stop the launcher with Ctrl+C. Never share the private session URL.

For a lighter Linux process lab, install Go 1.23+ and Debian package tools for the package exercises, and run:

```bash
bash scripts/start-experience.sh --nodes 2
```

This mode uses SQLite and requires no Docker or cloud account. Both modes execute real Linux work. The Docker version uses PostgreSQL and separately isolated agent containers, not separate physical hosts.

## Operator walkthrough

Fifteen controller-verified milestones cover four chapters. Instructions stay visible on the actual operation page; reading a page or clicking Next cannot manufacture successful results.

| Chapter | What you do | What you prove |
| --- | --- | --- |
| Discover & diagnose | Inspect each node, run catalog diagnostics, execute a scoped runbook | Actual machine inventory, health, package counts, per-node job records |
| Control changes & recover | Approve updates and configuration changes, compare drift, test a bad release and a failed service, downgrade | Canary and waves, unchanged unselected nodes, exact rollback, scoped automatic recovery |
| Maintain packages | Install a pilot package, upgrade, delay or cancel maintenance, restore a failed package, remove it | Real isolated dpkg database and payload verification, persistence across restart |
| Investigate security | Audit all nodes, approve a harmless file-integrity deviation, inspect findings, restore | Measured hashes, permissions and process controls, independent file readback and exact restoration |

[Step-by-step reviewer guide](docs/REVIEW.md) · [Console behavior](docs/EXPERIENCE.md) · [Security exercise](docs/SECURITY_LAB.md)

### What makes a change safe?

1. Select the exact scope and collect current measurements.
2. Review the before-state and approve or reject explicitly.
3. Verify the baseline again; start with one canary.
4. Expand in bounded waves only after successful verification.
5. Confirm actual after-state, or restore the previous artifact/configuration/package and verify again.

Rejected changes do not submit mutation jobs. A delayed start can be cancelled before mutation. Read-only replay never repeats work. Per-node history remains independently accessible beyond the global 50-job window.

### Inspect a node independently

From another terminal in the same running Docker checkout:

```bash
.venv/bin/python scripts/connect-node.py node-04
# Explicit opt-in local, unprivileged container shell:
.venv/bin/python scripts/connect-node.py node-04 --shell
```

Append `--linux-sudo` only if needed. The browser Terminal offers fixed, audited commands; it is not an unrestricted shell or SSH server. The optional local shell targets only a validated lab agent container. Work orders preserve a reproducible evidence trail.

## Architecture

```mermaid
flowchart LR
  U[Operator console / CLI] -->|Loopback HTTP + private session| O[Operator client]
  O -->|mTLS gRPC| C[Python control plane]
  C <-->|Atomic jobs + audit| D[(PostgreSQL / SQLite)]
  A[Linux agents] <-->|mTLS: heartbeat / claim / complete| C
  A --> G[Go inventory + versioned service]
  A --> W[Scoped worker, configuration, dpkg, integrity]
```

| Component | Responsibility |
| --- | --- |
| Python control plane | Authenticates requests, enforces action and target policy, persists jobs, leases and audit, coordinates deployment and recovery. |
| Linux agent | Authenticates with a unique certificate, claims its own work, executes an allowlisted action and returns measured evidence. |
| Go helper | Collects Linux inventory and implements the genuinely compiled versioned release artifacts and demo service. |
| PostgreSQL / SQLite | Stores job, identity, rollout, health and audit state. |
| Operator console | Displays measured state, guides experiments, scopes approvals, exports evidence and replays actual events. |

The protocol uses bounded **at-least-once delivery**, fenced attempts and persistent idempotency, not exactly-once delivery. Expired leases can be retried; stale completions are rejected. Identical request IDs return the existing job; conflicting reuse fails. A failed canary stops expansion and verifies restoration of the exact prior artifact digest.

## Engineering evidence

Owner-reported results on **17 December 2026**, using the original v1.0.0-rc.4 on a local four-container PostgreSQL lab:

| Measurement | Observed result |
| --- | ---: |
| Python unit tests | 86/86 passed |
| Go vet / race | Passed |
| Online and freshly service-probed agents | 4/4 |
| Successful fleet-acceptance jobs | 46 |
| Deliberately failed job | 1 (bad release) |
| Healthy release rollout, waves 1/2/1 | 1,182.14 ms |
| Failed canary rollback, exact digest restored | 3,095.86 ms |
| Mean monitor detection-to-resolution across four nodes | 644.78 ms |

The direct Chrome/PostgreSQL review of that archive also passed onboarding navigation, independent Docker agent diagnostics, scoped commands and runbooks, all eleven base browser operations, per-node history, software/configuration change orders, maintenance cancellation and the complete private package lifecycle. The owner interrupted the review after package removal, before the security tail and final receipt. **The complete exact-source direct-browser review and GitHub CI remain required.** The finalization patch adds progress and bounded Docker waits, without changing the runtime features. These are local single-run observations, not production SLAs. See the [acceptance record](docs/ACCEPTANCE.md) for historical and remaining gates.

## Verification

Stop any active Fleet lab first. Run the complete local checks:

```bash
bash scripts/review.sh --docker
```

Use `--linux-sudo` if local Docker access requires it. Go, make, Node.js, Git and browser system prerequisites are needed for the test suite. Existing Chrome/Chromium is preferred (important for Ubuntu 26.04); use `--browser-executable /usr/bin/google-chrome` to select explicitly. No global package installation or Docker pruning is performed.

| CI gate | What it validates |
| --- | --- |
| Source and protocol | Exact publication manifest, Python suite, Go vet/race, JS and shell checks |
| Process reference | Real SQLite agents, rollback, restart, health, offline rejoin and benchmark |
| Browser process reference | Full direct Chromium acceptance on SQLite |
| Supply chain | Trivy source secret and dependency vulnerability scans |
| Container reference | Exact-image scans, CycloneDX SBOMs, PostgreSQL durability and full direct Chromium acceptance |

The workflow is a gate, not evidence of a passing run until GitHub reports success. The stable release requires a successful review of these exact source bytes and all five CI jobs for the exact remote commit. The release gate downloads the verified CI artifact and attaches the scanned-image identities and CycloneDX SBOMs, without publishing private lab logs. See [release procedure](docs/RELEASE.md). Vulnerability scanning does not establish the absence of vulnerabilities.

## Security & boundaries

- Mutual TLS between the controller, operators and agents; node-scoped identity and bounded action catalog.
- Local-only browser interface with session authorization, origin checks and content security policy.
- Explicit mutation approval, canary validation, bounded retries, durable audit and exact rollback checks.
- Docker agent isolation: unprivileged process, dropped capabilities, read-only root filesystem and private state; no Docker socket exposed to agents.
- Integrity audits measure a private policy fixture, managed executable digest and permissions, identity-key metadata, UID and process controls. The defensive exercise changes only a fixed non-executable fixture. Passing these checks is not evidence that an OS is uncompromised.
- The Debian lifecycle uses one trusted data-only package and a per-agent alternate dpkg root. It is not general OS patching or arbitrary package installation.

This project does not provide production enrollment, arbitrary remote execution, host OS package upgrades, physical-machine reboot, durable maintenance scheduling, certificate rotation, HA or an EDR. Ansible/systemd staging examples require independent testing. Cleanup removes only the owned lab containers and networks; volumes, images and private evidence remain. Never publish `.lab`, credentials, private URLs or database contents.

## Further reading

[Deployment policy](docs/ROLLOUT.md) · [Reliability & metrics](docs/RELIABILITY.md) · [Container isolation](docs/CLUSTER.md) · [PostgreSQL](docs/POSTGRES.md) · [Package isolation](docs/PACKAGES.md) · [Development history](docs/DEVELOPMENT_HISTORY.md)

MIT licensed. Built as an independent engineering portfolio project.
