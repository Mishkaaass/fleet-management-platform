# Interactive operations center

This is the easiest way to learn the project. It is a real browser operator
interface backed by the existing mTLS controller client, not a simulation.
Fleet Operations defaults to English for portfolio review; the top bar switches to Hebrew with right-to-left layout. Technical records remain in English. All services and releases are synthetic, local to the lab.

## Launch

Linux, non-root user, Python with venv and OpenSSL. The lightweight process
mode also requires Go 1.23+; the container mode requires the existing supported
local rootful Docker/Compose environment. No cloud account is needed.

```bash
bash scripts/start-experience.sh
# OR: existing rootful Docker daemon + explicit sudo access
bash scripts/start-experience.sh --docker --linux-sudo
```

Open the complete private URL from the terminal. The session capability is in
the fragment; the browser sends it only to the local scenario routes. Keep the
terminal open. Do not send or publish the session URL. Browser refresh of that
same URL works; a new launcher creates a new token. Ctrl+C ends the lab.

Use `python scripts/cluster.py experience --nodes 4 --linux-sudo` from an
activated venv to see a canary and two-node batches. Start with two agents on
resource-constrained hardware. Both modes use one physical host; containers
share its kernel. The process mode uses SQLite, the cluster uses PostgreSQL.
The local process mode reports actual local resource statistics; container
inventory is not a physical machine or guaranteed cgroup-quota measurement.

## FleetOps console

Start on **Overview** to see current controller observations and the latest
committed events. The compact overview puts the controller event timeline above the node table, with the single actual lab group, latest rollout and recovery policy alongside it. Search by node name in the top bar or filter in the Nodes panel. Live follows current or latest fleet events; Replay and Next inspect recorded events only. All counts come from the Snapshot RPC. Unknown service
health is not failure. In the interactive lab each agent opts in to monitoring its own dedicated demo service. Every node can be selected for a scoped demo-service recovery exercise. Release service probes are separate. At interactive startup a discovery run submits five read-only jobs (plus one package probe when enabled) to each agent and waits for actual results; this new lab does not inherit history from a previous acceptance run.
The version and profile columns are the last reported probe or activation result,
not a continuously measured version. CPU count, memory and filesystem totals
are observed agent-environment values, not utilization or separate physical
machine capacity.

1. **Fleet**: choose any node. Its initial measurements, observation times and job IDs appear immediately after the discovery run completes. Inspect machine submits inventory, disk, demo-health, release-probe and configuration-probe jobs. Each individual read-only action is also available. The selected node stays in view while its committed execution events and result arrive. Test recovery requires an explicit confirmation and affects only the dedicated demo child. Select a recorded job to inspect its request ID, state and result.
2. **Jobs**: inspect request IDs, attempts, duration and result payload. Run
   the duplicate-request exercise with its checkpoint enabled. After the
   first real job finishes, inspect the audit record and click Resend same
   request. The same ID and one recorded attempt demonstrate idempotency,
   not exactly-once side effects for arbitrary systems.
3. **Rollouts**: deploy v2. Inspect persisted preflight and the canary, then
   later waves. Test the bad release. Compare baseline and restored SHA-256,
   the touched node list and nodes that were not activated. Verification is
   performed by the controller, not inferred from animation. A rejected bad
   release can correctly have zero target-version activations verified.
4. **Health & incidents**: select a lab node and stop only its dedicated demo child.
   The monitor requires two failed health observations to open an incident,
   schedules a bounded recovery task and verifies two healthy observations.
   The scenario performs an independent final task-level probe. The browser
   applies an additional 61-second cooldown per node between fault drills.
5. **Live activity**: choose the current run, a retained prior run or the
   latest fleet audit. Select an event to inspect its record, linked request
   and job IDs, and actual result when the completion has been recorded.
   Live follows incoming events. Replay, Play/Pause and previous/next control
   presentation only and never submit a task. Queue counts are current even
   during replay. Raw evidence can be expanded or exported as run JSON.
6. **Architecture**: review the logical responsibilities, authenticated RPC,
   database, agent execution and demo boundaries; open Prometheus metrics.

The optional after-first-job guided mode applies only to inventory and duplicate-request
scenarios. Work orders have a separate mandatory pre-change review. After the first real job completes, the next request is withheld
for up to 90 seconds. Inspect the result before continuing. A timeout retains
completed work and marks the scenario unverified. Elapsed scenario time
includes checkpoint waits, not just execution time. Rollout and recovery are
not paused by replay or the browser after approval.

The controller snapshot audit window is 80 rows; each scenario observer
retains up to 256 distinct rows. A saturated window with no overlap or a failed
final read is flagged. This is committed audit evidence, not a packet trace or
an exhaustive distributed tracing service. Jobs and rollouts shown in the
console are bounded to the latest 50 and five, respectively. The separate operator-only NodeDetails RPC returns the latest 16 jobs, 24 audit events, per-node counts and the latest successful inventory, disk and service observation plus the latest terminal release and configuration observations. These measurements remain accessible when older global rows leave the 50-job window. It is a bounded view, not a complete history export. The session retains the current and eight prior runs.

## Operational boundaries

- The default `up` command is still read-only; `experience` is explicit.
- Loopback only, random per-launch capability, exact Host/Origin, no CORS,
  strict scenario and node-task allowlists, bounded payload, one active operation, 48-run cap (including initial discovery). The continue route requires the same capability, Origin, exact current run ID and pending guided checkpoint.
  No browser-controlled Docker access, arbitrary RPC, shell or file paths.
- The browser session is not production authentication. Other local users can
  read the synthetic snapshot, and the host/account must be trusted. Do not
  forward ports or expose it to a network.
- Traces are held in memory (current plus eight prior runs). The controller
  persists its own task and rollout evidence. A timed-out observer does not
  cancel a previously accepted operation: inspect live records before retrying.
- Normal cluster shutdown removes only this project's containers and networks,
  retains volumes, images and private state. No global pruning. Repeated labs
  can still accumulate retained volumes and images. Review storage periodically.
- No remote machines or real production workload, no signed artifact pipeline,
  HA or enterprise certification. The existing restart persistence drill is
  separate from the browser scenarios: `python scripts/cluster.py demo`.

## Independent acceptance

```bash
GOMAXPROCS=2 GOFLAGS=-p=2 make test
python scripts/verify-experience.py
# Optional real PostgreSQL / Docker acceptance:
python scripts/verify-experience.py --docker --linux-sudo
```

The acceptance script uses real HTTP requests with the session capability and
then the same scenario handlers as the UI. It verifies unauthorized and unknown
requests fail, both actual guided checkpoints pause after the first completed
job, wrong or repeated continuation requests are rejected, all five scenarios
produce verified evidence, and recovery is rate limited. It also checks that
actual controller audit events are retained, unique and linked to real jobs.

v0.10.0 passed 49 Python tests, Go vet/race, five scenario HTTP acceptance
checks and two targeted node-task checks against real Linux agents and SQLite.
See `docs/fleetops-reference-run.json` for this revision's measured evidence.
Docker/PostgreSQL, direct browser acceptance and GitHub CI for this revision
are independent checks. The current build environment blocks Chromium's direct
loopback navigation. The browser test harness loads the shipped UI and relays
requests to the real local HTTP server. All seven operations, both guided checkpoints, replay without additional POSTs, Hebrew RTL and a narrow viewport passed through that harness. It is not a direct navigation/CSP test.

### v0.11.0 console verification

This revision changes the three experience presentation assets and documentation;
controller, agents, database, restricted HTTP API and Docker orchestration are
unchanged. The visual layout is based on an operations-console reference, not
on its fictional production counts. Only enrolled lab agents and actually
observed health, task and rollout records are displayed.

Verified in the build environment: 49 Python tests, Go vet and race tests, and
Chromium regression against a four-agent local SQLite lab using the HTTP relay
method above. All seven operations, two guided checkpoints, overview node
search, status filtering, read-only replay, navigation, Hebrew and mobile
layout passed. The desktop overview was visually inspected before and after
actual operations. Direct Chromium loopback navigation, PostgreSQL acceptance
for this UI revision, GitHub CI and production deployment were not verified.

For an already running v0.10.0 lab, the v0.11.0 HTML, CSS and JS can be copied
into its `fleet/` directory after backing up those three files. The loopback
HTTP server reads assets from disk on each request, so a browser refresh loads
the updated presentation without restarting containers. The v0.10.0 source
tree then has the v0.11.0 UI only; use the complete v0.11.0 archive for a clean
checkout.

## v0.12.0 reviewer acceptance

The approved v0.11.0 layout is retained. To independently verify the browser
workflow, stop any running Fleet lab and run `bash scripts/review.sh` (append
`--docker --linux-sudo` for authorized sudo-only Docker). This runs the native
suite and direct browser acceptance with two agents. The direct browser test
fails closed and never automatically uses the relay diagnostic. See
[reviewer guide](REVIEW.md) and [acceptance record](ACCEPTANCE.md).


## v0.15.0 operator work orders

Open **Work orders** directly or from a machine's Change software / configuration button. Choose software (`v1`, `v2`, deliberately failing `bad`), service configuration (`standard`, `responsive`, `conservative`), or a scoped service incident. Software/configuration scope accepts one to eight enrolled agents; Select all and the canary selector set the explicit order. The first selected canary is activated alone, then verified batches of at most two. Before approval the scenario submits only release, service and configuration probes. Rejecting or timing out performs no change. Approval is limited to three minutes and the exact active run; a fresh baseline comparison detects a changed release or profile before activation. This is a dedicated lab observer, not a general multi-operator change-ticket system.

The work order shows before/after release and configuration identities, per-node job evidence, touched scope, outcome and original audit events. The controller persists rollout state and schedules activation/rollback; the observer independently probes every enrolled agent before and after. The measured identity of unselected agents must be unchanged. These observations do not prove continuous uptime or physical server isolation. Manual downgrade is a new verified rollout to the chosen catalog version, not a promise of arbitrary historic package recovery.

Fleet consistency compares the last stored observations against a user-selected version and service profile. Unknown/offline agents are not counted as matching. Plan correction preselects only the known mismatches. It still requires preparation and approval, and all agents must be online for the independent whole-fleet checks. The comparison target is a local UI selection, not a persisted desired-state enforcement policy.

### Actual service settings

| Profile | Read timeout | Write timeout | Configured MaxHeaderBytes |
| --- | ---: | ---: | ---: |
| standard | 2000 ms | 2000 ms | 4096 |
| responsive | 1000 ms | 1000 ms | 2048 |
| conservative | 4000 ms | 4000 ms | 8192 |

The profile configures the real dedicated Go HTTP demo worker (not the separate versioned release worker). Go's HTTP server may reserve additional parsing buffer space; MaxHeaderBytes is the configured value, not an exact observed wire limit. The worker restarts with the selected settings, answers `/config` through its private socket, and the agent verifies the actual returned settings and service health. The profile is persisted atomically under the agent's private release state; the controller records and verifies the canonical settings digest. Configuration rollout failures use the same durable canary/rollback state machine as software. Restore a previous profile by selecting it in another work order. No arbitrary file paths, package-manager commands, uploaded scripts, or privileged OS configuration are allowed.

The optional `scripts/connect-node.py` tool is a separate, explicitly invoked local Docker-host utility. It checks the exact current project's agent, nonroot identity, mounts and isolation settings before fixed read-only diagnostics or the optional `--shell` entry. The browser and RPC never receive a shell or Docker API. The local shell has the same privileges as the agent; editing its private state can invalidate the lab. See README for the command.


## v0.16.0 operator walkthrough, console and runbooks

Getting started links to eight real workflows: discovery, node diagnostics, bulk diagnostics, fleet software update, single-node configuration, failed canary rollback, incident recovery and deliberate downgrade. The session records milestones from verified results rather than button clicks; it does not persist a user's training progress between fresh labs. The full fleet update milestone requires every enrolled node; the configuration milestone requires exactly one selected node. The normal job and audit records remain bounded.

Terminal accepts one of four fixed actions via the existing session-authorized task endpoint. It runs on the selected agent, not the browser or controller. `uname -srmo` and `df -h /` are executed with fixed argv. `dpkg-query -W` inventories installed packages and returns the total plus at most 60 sorted versions; an absent package tool is reported explicitly. `fleet processes` is an internal inspection of the agent and its dedicated child only, not arbitrary ps or a host process list. Results have job IDs and an execution trace. The separate Docker connection helper is offered as a copyable command in the same page, with no browser-mediated Docker access. It opens a genuine nonroot local container shell only after isolation validation. Manual commands are outside controller auditing and may affect private lab state.

Runbooks accept an explicit list of unique enrolled nodes and a fixed template: system (kernel, root disk, managed processes), packages (dpkg inventory), or service (health, release, configuration, managed processes). Each read-only check uses the ordinary job queue and agent completion; the result page lists exact selected nodes and supports JSON export. Offline targets fail closed, and concurrent work is refused. No arbitrary package installation or removal, OS upgrades, SSH service, uploaded scripts or root access were added. The process reference shares the host OS; the Docker reference reports container-visible observations.

## v0.17.0 package maintenance

The Work orders type selector includes Debian packages on explicitly opted-in
agents. It presents the exact selected scope, canary, existing package status,
optional 10/30 second start delay, approval, and independent before/after package
proof. The same controller rollout state machine enforces canary verification and
rollback. A waiting maintenance start can be cancelled without a mutation; the
observer rechecks the reviewed baseline after the delay. The four additional
Getting started milestones are recorded only from verified work orders. See
[package isolation and evidence](PACKAGES.md).

## Security center

The optional security-lab capability adds a separate assessment to the machine view and three evidence-based guided milestones: fleet audit, integrity drill and fixture restoration. Choose a node in Security center to inspect the measured policy and release hashes, modes, key metadata and process controls. The exercise requires explicit approval for one fixed non-executable fixture; baseline and post-change audits include every enrolled node and reject an unexpected change outside the target. The user can export the run and inspect the job records. See [security lab](SECURITY_LAB.md).

## First-run onboarding and navigation (v1.0.0-rc.4)

The default page is **Start here**, not the fleet overview. A live recommended step is selected from the controller’s existing verified milestones. Initial discovery is automatic; the first review invites the operator to inspect the collected machine data, then run a real diagnostic. The contextual guide persists across navigation, explains the exact buttons and expected evidence, and offers the adjacent next step only after a controller-verified result. Previous step moves back exactly one step, All steps returns to the numbered plan without changing the selected step, and Start over opens step 1 without modifying machines or clearing controller history. A previously verified step explicitly displays historical evidence, with instructions to repeat it manually if desired. The step position and verified workflow count are separate; restarting the tour is not resetting the lab. During an in-flight operation or approval, step navigation is disabled and the operator can resume the pending operation. All steps remain independently accessible, and **Explore the console** opens the ordinary overview. The guide does not submit work, approve changes or manufacture progress. Closing and reopening the same private session retains server milestones; starting a new lab resets them.
