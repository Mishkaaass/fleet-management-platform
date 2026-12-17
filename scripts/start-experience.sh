#!/usr/bin/env bash
# Local Linux only. Do not install system packages or modify Docker configuration.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
mode=lab
sudo_docker=0
nodes=2
while (( $# )); do
  case "$1" in
    --docker) mode=cluster; shift ;;
    --linux-sudo) sudo_docker=1; shift ;;
    --nodes) [[ $# -ge 2 && $2 =~ ^[2-8]$ ]] || { echo 'Choose 2-8 lab nodes.' >&2; exit 2; }; nodes=$2; shift 2 ;;
    *) echo 'Usage: bash scripts/start-experience.sh [--nodes 2-8] [--docker [--linux-sudo]]' >&2; exit 2 ;;
  esac
done
[[ $(uname -s) == Linux && $EUID != 0 ]] || { echo 'Run as an ordinary Linux user (Docker mode needs a local rootful daemon).' >&2; exit 2; }
command -v python3 >/dev/null
command -v openssl >/dev/null
args=(experience --nodes "$nodes")
if [[ $mode == lab ]]; then
  (( sudo_docker == 0 )) || { echo '--linux-sudo requires --docker' >&2; exit 2; }
  command -v go >/dev/null || { echo 'Install Go 1.23+ for the process lab, or use --docker.' >&2; exit 2; }
else
  command -v docker >/dev/null
  if (( sudo_docker )); then sudo -v; args+=(--linux-sudo); fi
fi
[[ -x .venv/bin/python ]] || python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
exec .venv/bin/python "scripts/$mode.py" "${args[@]}"
