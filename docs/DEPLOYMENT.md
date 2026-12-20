# Linux staging and service management

The default demo needs neither Ansible nor systemd. These are independent
candidate integration paths, not tested runtime claims. Use dedicated Linux
lab machines and your own approved account, never an existing work fleet.

## Stage one approved helper with Ansible

Install a compatible Ansible release in an isolated venv on your development
machine. Build the Linux helper locally. For heterogeneous nodes, build
and verify a separate artifact for each architecture; never bypass the check.

```bash
mkdir -p build
go build -trimpath -o build/fleet-node ./cmd/fleet-node
FLEET_SHA=$(sha256sum build/fleet-node | cut -d' ' -f1)
ansible-playbook -i ansible/inventory.example.ini ansible/stage-node.yml \
  -e fleet_lab_confirm=true \
  -e "fleet_binary=$PWD/build/fleet-node" \
  -e "fleet_sha256=$FLEET_SHA" \
  -e "fleet_arch=$(uname -m)" --check
```

Review the hosts and proposed changes. Only when they are correct, repeat
without `--check`. It verifies the source digest, stages the helper in a
dedicated versioned directory, verifies installed bytes and executes the
fixed read-only inventory action. No sudo, OS packages, active service change
or credential distribution. This is the first piece of a controlled rollout;
activation, canary gates, signed manifests and rollback must be built and tested
next. The example inventory is localhost, not real independent servers.

## systemd

`deploy/systemd/fleet-agent.service` is a reviewable system-unit example for a
non-root service account. It is not installed by the launcher. Before using it
on a dedicated VM, arrange an actual `fleet-agent` user, a protected venv and
Go helper under `/opt/fleet-management-platform`, and a unique CA-issued
client cert/key readable only by the service account. The example assumes a
local controller on port 50051. No demo disruption or automatic recovery is
enabled in the unit. Use the OS administrator's standard configuration process
and verify the sandbox against the intended systemd version. Do not run the
agent as root. `systemd-analyze verify` may require installed paths and an
actual account; no successful systemd boot is claimed here.

Distributed transport needs an explicit design for approved private network
interfaces, certificate SANs, renewal, revocation, per-node credential
isolation and firewalls. The controller currently binds loopback by design.

---

## From physical machines to a production fleet

This section explains the complete integration path, from cables and IP addresses to an authenticated job and its persisted result. It separates **verified implementation**, a **proposed isolated multi-host pilot**, and the **target production deployment**. Only the native/local process and isolated Compose acceptance are verified in the released lab. No independent physical-machine deployment or production service is certified. Never enroll an employer's, customer's or existing production machine in the pilot.

### 1. Start with the physical topology

Example: a dedicated management VM and two spare Linux machines, or three isolated Linux VMs. The addresses and DNS names below are fictional examples; assign real addresses through the administrator of your test network.

| Asset | Example identity | Role |
| --- | --- | --- |
| Management VM | fleet-controller.example.test / 192.0.2.10 | Controller, local operator CLI and private state database |
| Linux server A | node-01 / 192.0.2.21 | Native Python agent and Go helper |
| Linux server B | node-02 / 192.0.2.22 | Second independent native agent |
| Managed switch / router | Dedicated lab management network | Ethernet/VLAN connectivity and approved routing |
| Operator workstation | Separate authorized administrator | Provisioning, review and controlled access to management VM |

Connect each dedicated machine to the approved switch, attach the intended management VLAN (or private routed VM network), install Linux, assign addresses/reservations, configure DNS and synchronize time. On a remote site use an administrator-managed private VPN with appropriate access controls. Do not create a public listener, change an existing interface over SSH or assume the data network is an approved management network. IP addresses are transport locations, not machine identities.

```bash
# Read-only checks on each Linux test machine
uname -s
uname -m
ip -br address
ip route
getent hosts fleet-controller.example.test
timedatectl status
df -h /
```

The sample hostname must resolve to your actual dedicated management VM. Verify routes and SSH host keys out of band before connecting. The reference release was accepted on Linux x86-64. Build and test an architecture-specific helper for arm64 or embedded machines before claiming support.

### 2. Understand the connection model

| Connection | Current / proposed pilot | Target production design |
| --- | --- | --- |
| Agent to controller | Agent dials its own loopback tunnel; controller remains on 127.0.0.1:50051 | Outbound agent gRPC to private controller DNS:50051, with matching server certificate SAN |
| Pilot SSH transport | Approved node-to-management SSH on TCP 22; local forward only | Provisioning/break-glass access separately controlled; not a requirement of the native agent protocol |
| Controller to database | SQLite file in the pilot; verified PostgreSQL in isolated Compose | Restricted database role, private DB connectivity, TLS, backups and migrations; remote DB support needs implementation |
| Operator | CLI executed on management VM; existing local browser lab remains local | Authenticated private UI/API with individual RBAC, approvals, audit and access gateway |
| Controller to agents | No inbound agent listener; agents poll for scoped work | Same outbound-initiated pattern, with configurable scheduling and reconnect limits |

For this pilot, the SSH forward is a temporary transport bridge, not an implementation of distributed enrollment or a change to the controller's listener. Do not pass the Compose-only listener option on a host to obtain remote connectivity. No TLS hostname verification bypass or forwarding of the dashboard is needed.

### 3. Prepare the approved software

On each of the three dedicated Linux machines, as an ordinary non-root lab user, install Git, Python with venv, a compatible Go toolchain and OpenSSL through the administrator's approved package process. Ensure Git and Python dependencies can be retrieved from trusted sources. The controller need not build an agent helper for its own role.

```bash
# Fresh checkout only; do not overwrite another checkout.
git clone --branch v1.0.1 --single-branch \
  https://github.com/Mishkaaass/fleet-management-platform.git fleet-physical-pilot
cd fleet-physical-pilot
git rev-parse HEAD
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
```

The expected release commit is `8ac1237688d9885c1035254a1645685523de7ebd`. On each intended **agent** machine:

```bash
mkdir -p build
go build -trimpath -o build/fleet-node ./cmd/fleet-node
sha256sum build/fleet-node
./build/fleet-node inventory
./build/fleet-node disk
```

The last two commands are local read-only baseline measurements. Record the binary digest and compare the measurements to results returned through FleetOps later. This is a source-built lab helper; a local SHA-256 hash checks identity of bytes, not publisher authenticity. In a managed deployment the build pipeline would publish signed, architecture-specific immutable artifacts, SBOMs and provenance; installation verifies signature and digest before activation.

The existing [Ansible staging example](../ansible/stage-node.yml) can stage an approved binary, one host at a time, without becoming root or activating a service. See the staging instructions above. It is not a complete agent installer and does not distribute credentials.

### 4. Bootstrap temporary identities on the management VM

Use a new, private state directory. Run the commands from the management VM's fresh checkout. The directory creation fails if this path already exists; do not reuse or overwrite an old pilot's state.

```bash
(
  set -eu
  umask 077
  export FLEET_PILOT_STATE="$HOME/fleet-pilot-state"
  mkdir -m 700 "$FLEET_PILOT_STATE"
  .venv/bin/python - <<'PY'
import os
from pathlib import Path
from scripts.pki import generate

generate(Path(os.environ["FLEET_PILOT_STATE"]), [
    "fleet-controller", "fleet-operator",
    "node-node-01", "node-node-02",
])
PY
)
```

This uses the existing ephemeral lab CA (two-day validity, destroyed signing key after issuance). The exact certificate CN matters: the RPC handler strips the first `node-` prefix, so the CN `node-node-01` maps to the stored ID `node-01`. The certificate authenticates the caller; a node ID is not obtained from its IP or an arbitrary request argument. The server cert covers localhost / 127.0.0.1 for this loopback pilot. No external server name is needed inside the tunnel.

| Identity | Files and access |
| --- | --- |
| Controller | ca.crt, fleet-controller.crt, fleet-controller.key |
| Local operator | ca.crt, fleet-operator.crt, fleet-operator.key |
| Node A | ca.crt, node-node-01.crt, node-node-01.key only |
| Node B | ca.crt, node-node-02.crt, node-node-02.key only |

Private material is created centrally only for this disposable pilot. Use a separate trusted administrative transfer channel to place the three files for each node in a new private directory named `$HOME/fleet-pilot-pki` on that node, with mode 0700 on the directory and 0600 on its files; use the real approved account and verify the destination host key. Keep the operator and controller keys on the management VM. Never copy the whole state directory, put keys in Git, share the CA signing key, or give a tunnel-only SSH account access to the controller/operator state. For a durable installation, generate keys on each node, use a CSR-based enrollment service and dedicated protected CA, and implement rotation, revocation and unique enrollment approval.

### 5. Start the controller, then connect each independent agent

**Management VM — terminal 1**, in the release checkout, non-root:

```bash
STATE="$HOME/fleet-pilot-state"
env -u FLEET_DATABASE_URL .venv/bin/python -m fleet.server \
  --ca "$STATE/ca.crt" \
  --cert "$STATE/fleet-controller.crt" \
  --key "$STATE/fleet-controller.key" \
  --sqlite "$STATE/fleet.sqlite" \
  --port 50051 --port-file "$STATE/port"
```

This creates a dedicated SQLite database for the pilot. Keep the process running. In another terminal check the listener using `ss -ltn`; it must be on 127.0.0.1:50051, not a public interface. If the port is already used, stop and investigate rather than terminating another process. PostgreSQL is the full lab reference backend; see [CLUSTER.md](CLUSTER.md) and [POSTGRES.md](POSTGRES.md). The current store restricts standalone database addresses to loopback.

**Each agent — terminal 1:** establish an authorized local port forward to the management VM. The sample SSH account and hostname must be replaced with administrator-provided values. The server-side SSH account should be restricted to forwarding only to the approved loopback destination, with no unnecessary shell or file access; that server setup is outside FleetOps.

```bash
ssh -N -T -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=yes \
  -L 127.0.0.1:55051:127.0.0.1:50051 \
  pilot-tunnel@fleet-controller.example.test
```

Keep the tunnel in its own terminal. It carries encrypted gRPC connections to the controller. Do not disable host-key checking. Each independent machine has its own local 55051 port; no incoming agent RPC port is opened.

**Node A — terminal 2**, in its release checkout, non-root:

```bash
PKI="$HOME/fleet-pilot-pki"
.venv/bin/python -m fleet.agent \
  --target localhost:55051 \
  --ca "$PKI/ca.crt" \
  --cert "$PKI/node-node-01.crt" \
  --key "$PKI/node-node-01.key" \
  --binary "$PWD/build/fleet-node"
```

Repeat on Node B with its own `node-node-02.crt` and `node-node-02.key`. Do not use demo-service, auto-recovery, release-catalog, package or security-lab flags in this pilot. This limits the agents to the current fixed read-only inventory/disk/diagnostic behavior. The agent rejects root; the Go helper receives fixed action arguments, not an arbitrary shell command.

The implementation does not auto-discover devices or offer a remote enrollment API. After successful mutual TLS, the first Heartbeat records the authenticated node identity. It sends Heartbeat and Claim on a bounded polling loop. A connection failure produces a gRPC error and retry backoff; check network reachability, clock, tunnel, certificate validity and file permissions rather than weakening TLS.

### 6. Verify the complete path with real measurements

**Management VM — terminal 2**, same release checkout:

```bash
STATE="$HOME/fleet-pilot-state"
.venv/bin/python -m fleet.cli --state "$STATE" status
.venv/bin/python -m fleet.cli --state "$STATE" submit \
  --node node-01 --action inventory --request-id pilot-node01-inventory
.venv/bin/python -m fleet.cli --state "$STATE" submit \
  --node node-02 --action disk --request-id pilot-node02-disk
.venv/bin/python -m fleet.cli --state "$STATE" node --node node-01
.venv/bin/python -m fleet.cli --state "$STATE" node --node node-02
```

Submit returns a job ID, not completion. Repeat the read-only node details command until the relevant job is succeeded or failed. Match the returned measurement to the local helper output (disk availability may vary). The controller must never execute the task itself or send it to the other node. The database stores the scoped job, attempts, result and audit events. A repeated identical request ID returns the same job; a changed action with the same ID is rejected.

For a network failure drill, stop **only Node B's foreground pilot agent** using Ctrl+C, leave both machines and controller running, and check status. The current snapshot marks a node offline when its heartbeat age reaches five seconds; this is a lab threshold, not a recommended wide-area SLA. Restart that same agent with its original identity and confirm fresh observations. An offline or stale observation is not proof the underlying server or its application is unhealthy. Never trigger a real machine reboot or service failure.

Finish by stopping each pilot agent, its own SSH tunnel, and the foreground controller in their respective terminals with Ctrl+C. Keep the private state and recorded evidence for review. Do not publish machine inventories, certificates, raw logs or database files. Credentials expire; do not reuse them for another environment.

**Acceptance status:** these commands map to the released interfaces, but the complete multi-machine SSH-forwarded pilot has not been executed by the project. It must pass on dedicated hosts before it can be called verified. The already tested local browser experience is a separate path; this proposed pilot deliberately uses the operator CLI, not an invented remote UI launcher.

### 7. Move from manual pilot to managed deployment

The native agent is intended to be supervised as a system service, rather than kept alive in a terminal. Review the existing [systemd example](../deploy/systemd/fleet-agent.service). It assumes a pre-created non-root account, installed files, local certificate paths and a local controller at localhost:50051. It is not a remote installer. For an approved pilot with a managed tunnel, the service target would be the local tunnel endpoint; for future native private networking it would be the controller's private DNS address with a valid matching SAN. Never change the target without reviewing the network and identity boundary.

A production packaging design would create a locked service account, root-owned read-only application and helper directories, private identity directory readable only by that node's service, and separate writable state for the explicitly approved adapters. The OS administrator verifies ownership, service sandbox, restart policy and deployment rollback. The unit must pass validation on the actual Linux distribution and architecture. Review the actual installed unit and logs with `systemctl status fleet-agent`, `systemctl cat fleet-agent` and `journalctl -u fleet-agent -n 50 --no-pager` if a pilot administrator has installed it. No root agent, blanket sudoers permission, Docker socket mount or arbitrary remote command interpreter should be introduced.

### 8. How a real change would flow

| Phase | Proposed production operation | Existing lab evidence |
| --- | --- | --- |
| Prepare | CI builds and signs an approved artifact per architecture; stage exact version without activating | Real synthetic artifacts and SHA-256 checks; not a signed production registry |
| Approve | Individual operator, change ticket, maintenance window, asset scope and current measurements | Explicit lab work-order scope and approvals; no enterprise RBAC |
| Canary | Activate on one eligible node and verify application-specific probes | Lab canary, fixed artifacts, independent health checks |
| Expand | Small batches with defined health/error budget; stop on failures | Verified 1 / 2 / 1 four-node waves |
| Recover | Restore the last approved artifact/configuration, then verify fresh health and digest | Exact synthetic rollback and targeted child-service recovery |
| Close | Record before/after state, operator, change record, evidence and follow-up | Transactional job/audit rows and replay; no tamper-proof external audit |

The production adapters need their own signed artifact provenance, allowlisted application-specific operations, preflight and rollback contracts, minimum privileges and independent readback. A generic shell, global package installation or host reboot is not part of the existing protocol. Jobs can be delivered at least once; a durable lease protects controller state but does not guarantee exactly-once side effects. Real operations must be safe to retry or reconcile.

### 9. Production readiness checklist

| Required capability | What remains before live deployment |
| --- | --- |
| Remote connectivity | Explicit private listener configuration, approved firewall/VLAN/VPN routing, DNS SAN verification and multi-host transport testing |
| Machine identity | Trusted asset registry, per-node issuance and key protection, renewal, revocation, offboarding and duplicate-identity rejection |
| Operator access | Individual identities, least-privilege roles, approval separation, session handling and a private management gateway; current browser is local only |
| Packaging and execution | Signed packages, full dependency locks, architecture testing, hardened service units and narrow real-service adapters |
| Database reliability | Supported migrations, credentials rotation, encrypted private connections where needed, backup/restore tests and failover design |
| Safe operations | Read-only pilot first, then approved synthetic change tests, canary policies, independent measurements, failure containment and rollback exercises |
| Operational monitoring | Fleet/controller/queue/database indicators, alert routing, freshness thresholds appropriate to real networks, retention and capacity tests |
| Release acceptance | New exact-source review, actual hardware/VM acceptance, failure injection, security review, operational sign-off and documented limits |

**Go/no-go:** use the current released lab to learn and verify the engineering concepts. Use dedicated isolated hosts for the proposed read-only experiment. Do not declare production readiness or onboard real business systems until the missing controls have been implemented and independently accepted. The current four-agent evidence is evidence for the local lab, not a production certification or SLA.

[Security policy](../SECURITY.md) · [Protocol](../fleet/rpc.py) · [Agent](../fleet/agent.py) · [Go helper](../cmd/fleet-node/main.go) · [Rollout policy](ROLLOUT.md) · [Release evidence](RELEASE.md)
