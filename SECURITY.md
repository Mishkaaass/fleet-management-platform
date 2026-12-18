# Security boundaries

This is an independent local engineering lab, not an enterprise management
service. Use only a development host or machines that you administer and have
explicitly chosen for testing. No private work code, operational inventory or
customer data is required.

- By default controller gRPC and dashboard listen only on IPv4 loopback. The
  explicit Compose candidate binds gRPC inside its controller container; its
  sole published controller port is mapped to host loopback. gRPC requires
  mutual TLS. Certificate CN determines the node or operator identity; a node
  cannot submit work, read the entire fleet or claim a different node's work.
- The disposable CA is generated per run; its signing key is removed after
  issuing known identities. This is not enrollment, renewal or revocation
  infrastructure. All lab processes share one local OS account; the account
  owner can read all lab keys. Keep that account and the lab host trusted.
- The agent rejects root and dispatches fixed actions only. There is no remote/browser shell,
  arbitrary execution, host OS package-manager installation, secret collection, or generic
  file upload/download endpoint. Demo disruption affects only a child service
  started by that agent, and is explicitly enabled for the isolated lab nodes.
- Jobs have identity-scoped leases, bounded attempts, per-node queue limits,
  idempotent submission and fencing. At-least-once delivery remains possible;
  fencing protects the database state, not an arbitrary external side effect.
- The ordinary dashboard is read-only. The separate opt-in `experience` mode
  adds bounded POST routes: launch an approved scenario, submit an approved read-only task or a scoped synthetic-service recovery exercise to an explicitly enrolled lab node, or resume the exact waiting guided checkpoint. The targeted task route requires an exact node/action pair, refuses unknown nodes and non-allowlisted actions, and shares single-run and session limits. Per-node recovery applies a separate 61-second cooldown in addition to controller-side rate limiting.
  It requires an ephemeral session capability (URL fragment, sent in a request
  header), the exact loopback Host and matching Origin, bounded JSON input and
  a single active scenario. The browser never receives TLS private keys.
  Snapshot reads may reap expired leases as housekeeping. Local users with
  access to loopback can read synthetic results; the local account and host
  remain trusted. Do not expose or proxy this lab publicly. See docs/EXPERIENCE.md.
- Results are limited in size but authenticated nodes can still lie about their
  own results. This is not remote attestation. Audit rows are transactional,
  not tamper-proof against a database administrator. No retention policy yet.
- Python direct dependencies are pinned, not a complete hash-locked dependency
  graph. The candidate adds source/image scan gates; no current CVE scan result
  is claimed. PostgreSQL has owner-reported runtime evidence; native CI,
  Ansible and systemd remain to be verified.
- Phase 2 activates only fixed, locally built synthetic service binaries in private
  directories (disposable in the original lab, per-agent persistent volumes in
  the cluster candidate). SHA-256 checks detect mismatch against the trusted
  local manifest; they do not authenticate a publisher. Rollout creation requires
  the operator identity and explicit deployment-enabled nodes. No arbitrary
  remote artifact URL, path or command is accepted. See docs/ROLLOUT.md.
- No real OS package rollout, privileged recovery, distributed remote nodes,
  multi-tenant RBAC, HA, backups, certificate rotation or production load claims.
- The Compose candidate has no public listener, Docker socket mount, host PID
  namespace, privileged agents or arbitrary remote command. The database runs
  the stock image entrypoint with its ordinary initialization privileges; it
  is on a dedicated internal network. Agent and controller containers are
  non-root with dropped capabilities and read-only root filesystems. Their
  TLS files are per identity. Local Docker administrators remain trusted.
- The Go/Python container bases are pinned to official registry digests;
  PostgreSQL 16 on Alpine 3.24 is resolved to a registry digest for each run.
  The Debian 13 Python runtime replaces Debian 12 in response to the
  release-blocking CVE-2025-7458 and CVE-2023-45853 findings. The following
  candidate build also applies signed distribution package updates to both
  runtime images, and removes unused Python installation/bootstrap tooling
  after dependency validation. CI builds with no cache before image scans.
  The database candidate uses Alpine rather than Debian's still-affected
  libxml2 build (CVE-2026-6653). The old Go-compiled gosu executable is removed;
  the official entrypoint's user-switch command uses a byte-identical copy of
  the distribution's su-exec executable. The final database image contains
  only the effective patched filesystem, not inherited layers with removed
  files; package metadata is retained. Build-time UID/GID checks and a bounded
  read-only Docker check verify the final image contract and replacement bytes
  before the unchanged image scan. Fresh lab volumes only; no migration of an
  existing database is implied.
  Distribution updates are resolved at build time, not a byte-reproducible package lock;
  each tested image is recorded by exact local ID. Both image reports and
  SBOMs are collected even when a vulnerability gate fails; a success manifest
  is issued only if both images pass the unchanged gates. No exception or
  passing scan is claimed from this remediation alone. The standalone PostgreSQL example
  uses a mutable development tag and is not the release gate. The CA
  expires after two days; retained private state is forensic lab evidence,
  not a supported persistent production deployment.

Do not commit keys, database files, logs, `.env`, local state or real inventory.
Report vulnerabilities through the repository's private vulnerability reporting
if enabled; avoid posting credentials or reproduction details containing private data.

Phase 4 adds only opt-in health observations for the dedicated synthetic demo
worker. The controller limits automatic recovery submissions per incident and
fixed time window; lost job leases retain the existing bounded retry behavior.
Agent-reported observations are not attestation. Stale health is unknown.
The loopback metrics route exposes aggregate counts and recent sample durations
without identity labels. It does not add remote execution, public listeners,
external alert delivery or host service management. See docs/RELIABILITY.md.

Phase 5 scans source and exact local image IDs in CI. CRITICAL and fixable
HIGH findings block; unfixed HIGH findings remain visible in full reports.
An inability to scan fails the gate. Cleanup is project-scoped, never global
pruning or volume deletion. Legacy cleanup requires an exact project ID and
refuses running containers.

Phase 6 uses the existing operator identity server-side. The HTTP boundary has
no arbitrary RPC, shell, unregistered node ID, file path or Docker command input. The allowed
scenarios operate only on dedicated synthetic lab services. Local users can
still access the read-only snapshot, and the session token is not a substitute
for multi-user authentication. Keep the private URL and exported evidence
local; review all exports before sharing. A scenario timeout is reported as
not verified and does not cancel already accepted controller jobs. Inspect the
controller records before retrying. Ctrl+C cancels the scenario observer and
cleans the owned lab resources on normal shutdown.

Phase 9 adds read-only replay of captured committed audit events and two optional
bounded teaching checkpoints. The continuation endpoint accepts only the exact
active run ID and requires an authorized pending checkpoint; invalid, duplicate,
or unauthorized requests cannot create new work. The original checkpoints are allowed
between completed inventory tasks or before a duplicate submission, never
inside automatic recovery or rollout. v0.15 adds a pre-change work-order review. The observer excludes lease tokens and
private keys; actual job results can contain local system data. Review exports
before sharing. Replay never initiates controller mutations. Audit capture is
bounded and may be incomplete; it is not an immutable or exhaustive trace.

v0.12.0 adds separate optional browser-test dependencies and direct browser
acceptance gates. All cluster entry points share resource checks and refuse
another running Fleet cluster by default. The explicit relay diagnostic is
for isolated test environments only; it does not verify direct browser
navigation or CSP and is not used by CI. No application privileges or network
exposure were added. Owner-reported direct browser acceptance with two Docker
agents and PostgreSQL subsequently passed on 16 December 2026. GitHub CI and
source/image scan acceptance remain required for the published revision.


### v0.13.0 interactive fleet monitoring

All isolated interactive agents opt into the same bounded dedicated demo-worker monitoring. Legacy single-worker drills retain their negative authorization check on node-02. Browser fault injection remains scoped to node-01; the full-fleet acceptance script explicitly exercises every synthetic worker in its own fresh lab. No arbitrary shell, host-service control or production enrollment is added.

### v0.14.0 node workspace

The operator-only NodeDetails RPC and the local session-authorized node read endpoint return bounded persisted records without leases or private keys. The HTTP endpoint accepts only the exact enrolled lab node IDs. A read-only release probe is allowed only for an explicitly deployment-enabled node; install actions remain internal to the rollout state machine. Startup discovery submits fixed read-only jobs on the dedicated lab nodes. Targeted recovery performs the existing opted-in synthetic child-service drill on the selected node; it does not expose host commands, arbitrary recovery, Docker or host service management. Each run remains serialized, and the monitor's own recovery caps continue to apply. Stored resource measurements are observations, not live usage or physical-server capacity.


### v0.15.0 scoped changes and local inspection

The loopback work-order endpoints accept only enumerated catalog releases, fixed service profiles, a scoped incident, exact enrolled lab nodes and an explicit active-run approval or rejection. A reviewed baseline is remeasured before submission; rejection and review timeout do not enqueue a mutation. The controller checks operator identity and node capability, reserves selected nodes in its transaction, and controls preflight, canary, waves and exact rollback. This is not production approval authorization or atomic exclusion of a second trusted local operator between review and submission. Runtime configuration targets only the opted-in dedicated demo worker on deployment-enabled agents. The fixed configuration apply actions are internal to the rollout state machine; an operator cannot submit arbitrary configuration actions, commands, paths or package uploads. The agent checks its actual local Unix-socket readback and stores the profile in its private persistent state. Rollback verifies the previous canonical configuration digest. Agent reports remain trusted, not attested. A bounded rollout may report rollback failure, which requires operator intervention.

The optional local `connect-node.py` utility is outside the HTTP/RPC plane. It uses the already authorized local Docker engine, checks the exact active agent in the current source tree, same nonroot UID/GID, restricted root filesystem, capability settings and expected private mounts, and executes fixed diagnostics unless the local operator explicitly requests `--shell`. The shell can access its own private lab state and identity; it is not a read-only or production access control mechanism. Host Docker administrators are already trusted. Never publish session URLs, keys or unrestricted command output. Docker-shell runtime acceptance must be checked on a real supported local engine; unit tests check target validation.


### v0.16.0 bounded remote diagnostics

The new catalog actions are read-only and use fixed argument arrays, timeouts and a sanitized subprocess environment; the browser and RPC do not accept command strings, executable paths, environment variables or arbitrary PIDs. Managed-process inspection reads only the agent and its dedicated child status fields. Host package reporting exposes a bounded sample and count, not host package-manager mutations. The separate v0.17 isolated package exercise is described below. The runbook endpoint validates exact unique enrolled nodes and a finite template and uses the normal serialized experience observer. The operator certificate, per-node leases, local session token, Origin/Host checks and existing HTTP restrictions remain in force. Diagnostic results can include local package or system information; do not publish raw evidence without reviewing it. The optional local Docker shell is a separate, nonroot local operation with the existing isolation validation; the browser only displays a command and never invokes Docker itself. It is not SSH, remote root access, or a production terminal broker. The new guide's milestone data is private and session-scoped.

## v0.17 isolated package lifecycle and maintenance start

Only agents with explicit `--lab-packages`, private deployment state and demo
opt-in advertise package capability; controller authorization independently
checks it. Only `package_probe` is a direct operator job; fixed `package_apply_*`
operations are rollout-internal. The trusted local data-only package is
assembled from fixed content, has no dependency or maintainer script and is
never accepted from the network or an upload. The nonroot agent runs bounded
argument arrays with a private alternate dpkg root and private log. It rejects
symlink/special-file/hardlink entries in that root before operations. The
existing local account and Docker administrator are trusted; this is not a
security sandbox for arbitrary `.deb` files or protection against concurrent
malicious same-UID edits. Host package databases are not targeted. The
controller verifies known package state and payload identity; package absence
is a verified desired state rather than service health. A failed rollback is
reported, not treated as successful.

The bounded 10/30-second maintenance start delay is session-local. Approval
selects the exact scope and desired state. During the delay cancellation
prevents mutation. After the delay the observer rechecks the reviewed baseline.
No persistent scheduler, remote OS reboot, production maintenance deadline, or
additional privileges are introduced.

## Final release gate

The owner-only release helper binds a successful local four-agent PostgreSQL review to the SHA-256 of every reviewed source path and its bytes. It stages the explicit manifest, validates the index and refuses unexpected untracked paths, a mismatched GitHub account or an unrelated origin. Before any public push it runs the pinned checksum-verified secret scanner on a temporary copy of only the manifest. Stable publication requires all five named GitHub Actions jobs on the exact remote main commit to succeed, including vulnerability gates and SBOM generation. The review receipt is private and local; it is not signed and cannot prove that an untrusted local administrator did not fabricate it. Do not treat release status as production certification.

## v1.0.0-rc.2 defensive security exercise

The dedicated experience launchers explicitly opt in with `--security-lab`,
requiring a nonroot demo agent and private persistent deployment state. The
controller records an independent security capability and rejects the three
fixed actions on other nodes. The browser requires the existing authenticated
loopback session and review of a one-node drill/repair plan. A trusted operator
certificate can submit the finite actions directly; approval is an educational
workflow, not a production authorization service.

The audit reads only fixed, locally owned paths and selected `/proc/self/status`
fields. The identity key is inspected by metadata only, never read by this
audit or exported. Fixed file reads are bounded and reject symlinks, special
files, hard links and unexpected ownership. Mutation is an atomic write of
known non-executable bytes to the private `security-lab/managed-policy.conf`
fixture, with a predetermined mode. Missing fixture state is not silently
reset when an existing security directory is reopened. Repair refuses
unexpected links or file types. No executable, key, OS security configuration,
network, authentication database or host filesystem is targeted for mutation.
The fixture is an instructional file, not a real firewall/access-control policy.

Reports are internally validated and recorded as scoped observations, not
attested or independently trusted against a malicious agent. Only the specific
fixture is repaired; unrelated findings remain visible. The local account,
release catalog, controller and Docker administrator are trusted. This does
not protect against concurrent malicious same-UID edits, prove absence of
compromise, implement EDR/SIEM, scan CVEs, isolate physical machines or replace
forensic procedures. Never overwrite real incident evidence.
