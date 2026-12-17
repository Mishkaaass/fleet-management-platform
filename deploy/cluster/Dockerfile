# Go/Python image index digests observed in the owner-reported phase-4 build.
# Review and scan updated digests before replacing these candidate pins.
FROM golang:1.26-bookworm@sha256:3b99e9aac875be108f84977411858dff8155b1ee26f154a4c025139f7b3353ff AS build
ENV GOMAXPROCS=2 GOFLAGS=-p=2
WORKDIR /src
COPY go.mod ./
COPY cmd/ ./cmd/
RUN set -eux; mkdir -p /out/catalog; CGO_ENABLED=0 go build -trimpath -o /out/fleet-node ./cmd/fleet-node; \
    for v in v1 v2 bad; do CGO_ENABLED=0 go build -trimpath -ldflags="-X main.releaseVersion=$v" -o /out/catalog/$v ./cmd/fleet-node; done
FROM python:3.13-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3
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
