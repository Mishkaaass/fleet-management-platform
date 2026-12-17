#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv fleet_password FLEET_DB_PASSWORD
CREATE ROLE fleet_app LOGIN PASSWORD :'fleet_password' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
ALTER DATABASE fleet_lab OWNER TO fleet_app;
SQL
