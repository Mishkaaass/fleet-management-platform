#!/usr/bin/env bash
# Reproducible local acceptance. No global package installation or Docker pruning.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
[[ $(uname -s) == Linux && $EUID != 0 ]] || { echo 'Run as a normal Linux user.' >&2; exit 2; }
mode=process
args=(--nodes 4)
fleet_args=(--nodes 4)
sudo_docker=0
while (($#)); do
  case "$1" in
    --docker) mode=docker; shift ;;
    --linux-sudo) sudo_docker=1; shift ;;
    --browser-executable) [[ $# -ge 2 && -x $2 ]] || { echo 'An executable Chromium path is required.' >&2; exit 2; }; args+=(--browser-executable "$2"); browser_supplied=1; shift 2 ;;
    *) echo 'Usage: bash scripts/review.sh [--docker [--linux-sudo]] [--browser-executable PATH]' >&2; exit 2 ;;
  esac
done
if ((sudo_docker)) && [[ $mode != docker ]]; then echo '--linux-sudo requires --docker' >&2; exit 2; fi
if [[ $mode == docker ]]; then args+=(--docker); fleet_args+=(--docker); fi
if ((sudo_docker)); then args+=(--linux-sudo); fleet_args+=(--linux-sudo); sudo -v; fi
for tool in python3 openssl make node git; do
  command -v "$tool" >/dev/null || { echo "Missing prerequisite: $tool" >&2; exit 2; }
done
command -v go >/dev/null || { echo 'Install Go for the native test suite first.' >&2; exit 2; }
[[ -x .venv/bin/python ]] || python3 -m venv .venv
export GOMAXPROCS=2 GOFLAGS=-p=2
.venv/bin/python -m pip install -r requirements-browser.txt
.venv/bin/python -m pip check
make test
for js in fleet/dashboard.js fleet/experience.js fleet/trace.js; do node --check "$js"; done
for script in scripts/*.sh; do bash -n "$script"; done
test -z "$(gofmt -l cmd)"
if ((sudo_docker)); then sudo -v; fi
.venv/bin/python scripts/fleet_acceptance.py "${fleet_args[@]}"
if [[ ${browser_supplied:-0} == 0 ]]; then
  # Use an existing compatible system browser before downloading a test browser.
  # Ubuntu 26.04 is not supported by the pinned Playwright Chromium installer.
  for browser in google-chrome google-chrome-stable chromium chromium-browser; do
    if executable=$(command -v "$browser") && [[ -x $executable ]]; then
      args+=(--browser-executable "$executable")
      browser_supplied=1
      printf 'Using existing browser: %s\n' "$executable"
      break
    fi
  done
  if [[ ${browser_supplied:-0} == 0 ]]; then
    .venv/bin/python -m playwright install chromium
  fi
fi
if ((sudo_docker)); then sudo -v; fi
.venv/bin/python scripts/verify-browser.py "${args[@]}"
echo 'Full four-node local acceptance passed. GitHub CI, image scans and release gates are separate.'
