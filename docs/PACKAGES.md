# Isolated Debian package management

The exercise models why operators need a central package lifecycle: install a
pilot, converge a fleet, contain an invalid upgrade, remove retired software,
and prove unselected machines were not affected. It uses **real dpkg operations**,
not a package-status simulation. It intentionally does not patch the OS.

## Architecture and proof

- Each opt-in agent has a separate `package-root` inside its private persistent
  release state. The database is `package-root/var/lib/dpkg`, not `/var/lib/dpkg`
  of the host or container OS. A dedicated local dpkg log is kept in the root.
- `dpkg-deb` creates a fixed data-only package named `fleet-maintenance-demo`.
  The agent uses unprivileged `dpkg --root ... --force-not-root` to install,
  downgrade or purge it. No arbitrary package, repository, script or pathname
  is accepted. Only a fixed text payload is installed.
- `dpkg-query` reads the actual database; the agent hashes the installed file.
  The controller checks exact expected identity, status and payload SHA-256.
  For absence, the package query must report it missing and its payload must
  be absent. The digest of the empty byte sequence is the absence marker.
- A purposely invalid version `3.0-1` installs a fixed invalid payload. The
  verification policy rejects it even if the package manager succeeded; the
  controller never proceeds past the canary and attempts to restore the prior
  per-node state (including absence).
- Browser approval is distinct from controller scheduling. Only the exact
  enrolled scope is selected for mutation. Separate read-only jobs verify all
  enrolled agents before and after and reject a changed reviewed baseline.
- An optional 10 or 30 second delay begins at approval. Cancellation is accepted
  while waiting; it cannot cancel an already submitted rollout. There is no
  durable scheduling service, automatic OS restart, or guaranteed deadline.

## Independent inspection

In the selected nonroot **Docker agent shell**:

```sh
dpkg-query --admindir=/var/lib/fleet/release/package-root/var/lib/dpkg -W fleet-maintenance-demo
cat /var/lib/fleet/release/package-root/usr/share/fleet-maintenance/version.txt
sha256sum /var/lib/fleet/release/package-root/usr/share/fleet-maintenance/version.txt
cat /var/lib/fleet/release/package-root/dpkg.log
```

The package and its payload are absent after purge. Compare the hash and version
with the measured job output. The normal Terminal package-inventory command
instead queries the environment's original OS package database, read-only.

## Boundaries

The alternate root is not a generic sandbox: no untrusted packages or scripts,
no root, no network repositories, no dependency solving, no real host patching.
Local same-UID users and Docker administrators are trusted. No arbitrary SSH
access, root login, or machine reboot is exposed. The lightweight process mode
requires existing Debian tools; other Linux systems can use the Docker lab.
