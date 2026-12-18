# Official image index digests; scan the exact built runtime before release.
# Debian 13 runtime addresses CVE-2025-7458 and CVE-2023-45853.
# The launcher resolves the official PostgreSQL base to its immutable digest.
ARG POSTGRES_BASE=postgres:16-alpine3.24
FROM ${POSTGRES_BASE} AS database-runtime
# The Debian 13 libxml2 build is still affected by CVE-2026-6653.
# Alpine's newer libxml2 and packaged su-exec replace the affected library
# family and the old Go-compiled gosu binary. Preserve the official entrypoint
# contract and verify the privilege drop; never run the database as root.
RUN apk upgrade --no-cache \
    && apk add --no-cache su-exec \
    && rm -f /usr/local/bin/gosu /usr/local/bin/su-exec \
    && ln -s "$(command -v su-exec)" /usr/local/bin/gosu \
    && test "$(gosu postgres id -u)" = "$(id -u postgres)" \
    && test "$(gosu postgres id -g)" = "$(id -g postgres)" \
    && test "$(gosu postgres id -u)" != 0

FROM golang:1.26-bookworm@sha256:3b99e9aac875be108f84977411858dff8155b1ee26f154a4c025139f7b3353ff AS build
ENV GOMAXPROCS=2 GOFLAGS=-p=2
WORKDIR /src
COPY go.mod ./
COPY cmd/ ./cmd/
RUN set -eux; mkdir -p /out/catalog; CGO_ENABLED=0 go build -trimpath -o /out/fleet-node ./cmd/fleet-node; \
    for v in v1 v2 bad; do CGO_ENABLED=0 go build -trimpath -ldflags="-X main.releaseVersion=$v" -o /out/catalog/$v ./cmd/fleet-node; done
FROM python:3.13.18-slim-trixie@sha256:09a17cad02668ae61ece136b4fd36ac3849e14f670ebedb637ea3e15580525bc AS fleet-runtime
ARG LAB_UID=1000
ARG LAB_GID=1000
WORKDIR /app
# A pinned upstream base can predate a Debian security advisory. Refresh its
# installed packages inside the image, never on the operator's host.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get -y --with-new-pkgs upgrade \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt requirements-postgres.txt ./
# Install application dependencies, then remove unused Python build/bootstrap
# tooling and its bundled code, not just scanner metadata. pip check must pass
# after removing optional tooling. These runtime containers never use pip.
RUN python -m pip install --no-cache-dir -r requirements-postgres.txt \
    && python -m pip uninstall --yes setuptools msgpack urllib3 \
    && python -m pip check \
    && python -m pip uninstall --yes pip \
    && python -c 'import pathlib,shutil,sysconfig; shutil.rmtree(pathlib.Path(sysconfig.get_path("stdlib"))/"ensurepip")' \
    && python -c 'import importlib.util; assert all(importlib.util.find_spec(n) is None for n in ("pip","ensurepip","setuptools","msgpack","urllib3"))'
COPY fleet/ ./fleet/
RUN python -c 'import fleet.agent, fleet.server, fleet.packages, fleet.security_lab; import grpc, psycopg, google.protobuf'
COPY --from=build /out/ /opt/fleet/
RUN python -c 'import hashlib,json,pathlib; p=pathlib.Path("/opt/fleet/catalog"); (p/"manifest.json").write_text(json.dumps({v:hashlib.sha256((p/v).read_bytes()).hexdigest() for v in ("v1","v2","bad")}))' \
    && mkdir -p /var/lib/fleet && chown "$LAB_UID:$LAB_GID" /var/lib/fleet && chmod 700 /var/lib/fleet \
    && touch /var/lib/fleet/.volume-initialized && chown "$LAB_UID:$LAB_GID" /var/lib/fleet/.volume-initialized \
    && chmod 600 /var/lib/fleet/.volume-initialized
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER ${LAB_UID}:${LAB_GID}
