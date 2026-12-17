#!/usr/bin/env bash
# CI-only install from a reviewed immutable upstream release. No sudo or curl|sh.
set -euo pipefail
version=0.77.0
checksum=8bae635124385ea8e63dfbf5308ea30df8de6326a01be38368360b67de65977a
[[ "$(uname -m)" = x86_64 ]] || { echo 'Expected Linux amd64 CI runner'; exit 1; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
base="https://github.com/aquasecurity/trivy/releases/download/v$version"
archive="trivy_${version}_Linux-64bit.tar.gz"
list="trivy_${version}_checksums.txt"
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --max-time 180 "$base/$list" -o "$list"
printf '%s  %s\n' "$checksum" "$list" | sha256sum -c -
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --max-time 300 "$base/$archive" -o "$archive"
awk -v n="$archive" '$2==n { print; count++ } END { if(count!=1) exit 1 }' "$list" > expected.sha256
sha256sum -c expected.sha256
mkdir -p "$RUNNER_TEMP/fleet-tools"
tar -xzf "$archive" trivy
install -m 0755 trivy "$RUNNER_TEMP/fleet-tools/trivy"
echo "$RUNNER_TEMP/fleet-tools" >> "$GITHUB_PATH"
