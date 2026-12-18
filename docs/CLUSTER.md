# Phase 3 — container fleet and restart verification

## Start safely

The new path is an isolated teaching cluster on a single Linux Docker host.
Use a normal local account. It does not modify existing services or install
system packages. The first image build downloads images and Python packages.
The Go helper and fixed teaching releases are built inside the image.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
make test
python scripts/lab.py restart-demo --nodes 4
```

The preceding command uses SQLite and real processes, not Docker. For the
container path verify the local engine and Compose installation first:

```bash
docker version
docker compose version
python scripts/cluster.py demo --nodes 4
```

If Docker access requires sudo and you are authorized, use `sudo -v`,
then `python scripts/cluster.py demo --nodes 4 --linux-sudo`. The helper invokes
only Docker via `sudo -n`; do not run Python as root or modify socket permissions.
The candidate requires a standard rootful local Linux engine without userns
remapping. It refuses remote/context overrides. Do not target a work machine
or production host. Start with four agents. Reserve approximately 3 GB RAM
for runtime containers and additional memory for builds, and at least 8 GiB
free disk (this is an approximate guard, not a capacity guarantee).

The test does all of the following:

1. Builds the candidate and starts the PostgreSQL database, controller and
   separately named agents. Each has its own certificate and writable volume.
2. Runs real mTLS authorization checks, inventory, a service fault and recovery.
3. Updates all agents to v2, gates expansion on a healthy canary and rejects
   an intentionally unhealthy release. Verifies exact rollback.
4. Stops node-01; waits for its actual heartbeat to expire. Queues inventory
   for the offline node and confirms that the job is queued.
5. Stops both controller and database, starts them again, and checks that the
   queued job, prior rollback and request-id mapping survived in PostgreSQL.
6. Recreates node-01's container using its original volume. Verifies the same
   queued job completes on the first attempt and all v2 digests are healthy.

`demo` now removes only the containers and networks of its generated Compose project,
retaining images, volumes and the private `.lab/fleet-cluster-...` directory for review.
A completed run writes `evidence.json` there; never publish the directory or
its Compose config (it contains credentials). No prune or volume deletion.
A new invocation uses a new project. If Docker access fails during cleanup,
use the exact scope printed by the launcher from this checkout:

```bash
# Replace PROJECT with the exact fleet-cluster-... identifier printed earlier.
docker compose --project-name PROJECT --project-directory "$PWD" \
  --env-file ".lab/PROJECT/empty.env" -f ".lab/PROJECT/compose.json" down
```

Use the same authorized local Docker access path as before. Do not run `down -v`.

## Live review

```bash
python scripts/cluster.py up --nodes 8
```

Open http://127.0.0.1:18788/ and keep the terminal open. The read-only dashboard
uses actual gRPC results. The CLI uses the printed state directory. Use Ctrl+C
to stop the cluster. The original process lab remains independent. Do not
restart or modify other projects. The dashboard remains loopback-only.

## Design and limits

- Each agent has separate process/network namespace, identity and local state
  volume. Containers still share a host kernel; they are not separate VMs.
- Agents and controller use a non-root UID, no ambient Linux capabilities,
  read-only root filesystem, restricted resource allocations, private TLS
  mounts and no Docker socket. DB and agent networks are internal; only the
  controller's gRPC port is published on loopback for the local operator.
- The controller needs the dedicated PostgreSQL `fleet_app` role. Agents never
  get the DB credential. The stock PostgreSQL entrypoint initializes its own
  data directory; trusted local Docker administrators can access credentials.
- Agent restart uses the exact bytes of the persisted active release to infer
  its version. Unknown bytes are refused. A known bad release is not silently
  reset to v1; the controller can roll it back. File/directory fsync and atomic
  rename protect replacement, and a file lock excludes concurrent local owners.
- The lab CA and identities expire after two days. No automatic renewal,
  production enrollment, remote SSH access or real OS package installation.
- Go/Python base images are digest-pinned. The launcher resolves the official
  PostgreSQL 16 Alpine 3.24 base to a registry digest before building. Both
  project-scoped runtime images receive signed distribution package updates
  at build time; the Fleet runtime omits unused Python installer tooling.
  The PostgreSQL runtime retains the official entrypoint and startup contract,
  with the old gosu binary replaced by a byte-identical copy of the signed
  Alpine su-exec package executable. Its effective filesystem is copied into
  a fresh single-layer image, so the obsolete executable is not shipped in
  inherited layers. A pre-scan Docker readback verifies the layer count,
  startup metadata, installed package, replacement bytes and nonroot
  PostgreSQL 16 execution. Fresh volumes are created for each lab; do not
  attach older Debian database volumes.
  CI scans the two
  resulting image IDs before startup with fresh build layers. This is not a
  byte-reproducible package lock or a production security certification.
  Image builds need registry, package repository and Python package access.
- The cluster CI job is provided but not executed in the creation environment,
  which has no Docker daemon or PostgreSQL service. Compose topology tests are
  not a substitute for a passing runtime drill. Ansible and systemd also still
  need a dedicated deployment acceptance run.

## Reclaim old stopped fleet networks

Old launchers stopped containers without removing networks. Use the exact
printed project identifier, previewing and then applying explicitly:

```bash
python scripts/cleanup.py fleet-cluster-123456abcdef --linux-sudo
python scripts/cleanup.py fleet-cluster-123456abcdef --linux-sudo --apply
```

Replace the example ID. This refuses running projects and removes only objects
with the exact Compose project label, not volumes or images. Old container logs
are lost; save needed logs first. Do not run concurrently with start/stop of
the same project. No global prune.

Compose and Go parallelism are limited to two. At least 8 GiB free disk and
1536 MiB + 192 MiB per agent available memory are required. These guards are
not thermal guarantees; start with two agents on a laptop.

### Startup failure evidence

A failed startup never bypasses enrollment. Deterministic controller RPC errors
are reported directly. If the expected agents do not become online, the error
reports the last observed missing/offline node IDs. Before removing its own
containers and networks the launcher saves bounded `container-tail.log` (both
output streams) and `container-status.log` in its private `.lab/fleet-cluster-*`
directory. Inspect them locally; do not publish logs, TLS material or Compose
configuration. Named volumes and image data are retained.
