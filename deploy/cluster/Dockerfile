# Official image index digests; scan the exact built runtime before release.
# Debian 13 runtime addresses CVE-2025-7458 and CVE-2023-45853.
FROM golang:1.26-bookworm@sha256:3b99e9aac875be108f84977411858dff8155b1ee26f154a4c025139f7b3353ff AS build
ENV GOMAXPROCS=2 GOFLAGS=-p=2
WORKDIR /src
COPY go.mod ./
COPY cmd/ ./cmd/
RUN set -eux; mkdir -p /out/catalog; CGO_ENABLED=0 go build -trimpath -o /out/fleet-node ./cmd/fleet-node; \
    for v in v1 v2 bad; do CGO_ENABLED=0 go build -trimpath -ldflags="-X main.releaseVersion=$v" -o /out/catalog/$v ./cmd/fleet-node; done
FROM python:3.13.18-slim-trixie@sha256:09a17cad02668ae61ece136b4fd36ac3849e14f670ebedb637ea3e15580525bc
ARG LAB_UID=1000
ARG LAB_GID=1000
WORKDIR /app
COPY requirements.txt requirements-postgres.txt ./
RUN python -m pip install --no-cache-dir -r requirements-postgres.txt && python -m pip check
COPY fleet/ ./fleet/
COPY --from=build /out/ /opt/fleet/
RUN python -c 'import hashlib,json,pathlib; p=pathlib.Path("/opt/fleet/catalog"); (p/"manifest.json").write_text(json.dumps({v:hashlib.sha256((p/v).read_bytes()).hexdigest() for v in ("v1","v2","bad")}))' \
    && mkdir -p /var/lib/fleet && chown "$LAB_UID:$LAB_GID" /var/lib/fleet && chmod 700 /var/lib/fleet \
    && touch /var/lib/fleet/.volume-initialized && chown "$LAB_UID:$LAB_GID" /var/lib/fleet/.volume-initialized \
    && chmod 600 /var/lib/fleet/.volume-initialized
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER ${LAB_UID}:${LAB_GID}
