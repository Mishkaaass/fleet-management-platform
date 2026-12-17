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
