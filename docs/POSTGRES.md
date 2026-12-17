# PostgreSQL integration candidate

The local reference uses a disposable SQLite database. This optional path uses
real PostgreSQL, not a mock, and the same store and gRPC code. It needs Docker
Compose v2 and `requirements-postgres.txt`, or an explicitly authorized empty
database named `fleet_lab` with the restricted application role `fleet_app`
on loopback. It has not run in the artifact
creation environment; the included CI job is a candidate verification gate.

From the repo root, in a local venv (no sudo pip):

```bash
source .venv/bin/activate
python -m pip install -r requirements-postgres.txt
export FLEET_PG_ADMIN_PASSWORD="$(openssl rand -hex 24)"
export FLEET_DB_PASSWORD="$(openssl rand -hex 24)"
export FLEET_DB_PORT=15432
export FLEET_DATABASE_URL="postgresql://fleet_app:${FLEET_DB_PASSWORD}@127.0.0.1:${FLEET_DB_PORT}/fleet_lab"
export FLEET_PG_PROJECT="fleet-review-$(openssl rand -hex 4)"
docker compose -p "$FLEET_PG_PROJECT" -f compose.postgres.yaml up -d --wait
python scripts/lab.py demo --postgres
```

If authorized Docker access requires sudo, use `sudo --preserve-env=FLEET_PG_ADMIN_PASSWORD,FLEET_DB_PASSWORD,FLEET_DB_PORT docker compose ...` only when permitted by your sudo policy; do not modify Docker socket permissions. The DB listens only on loopback. A new project/volume is created; initialization creates a non-superuser application role owning its dedicated database. Passwords reside in the local shell and container environment, visible to authorized Docker administrators. Do not paste them or shell traces in issues.

Stop only your own project, keeping its volume:

```bash
docker compose -p "$FLEET_PG_PROJECT" -f compose.postgres.yaml stop
unset FLEET_DATABASE_URL FLEET_DB_PASSWORD FLEET_PG_ADMIN_PASSWORD
```

The demo refuses a nonempty fleet database. It intentionally preserves the
PostgreSQL evidence in its dedicated volume, so use a fresh project and
port (or stop the prior project first) for a new independent run. No volume
removal command is provided. Do not target an existing database. The schema
bootstrap is not yet a production schema migration system. The transaction
advisory lock serializes all mutations for this small fleet; throughput is
not certified. PostgreSQL image/dependency locks and scans are future work.
