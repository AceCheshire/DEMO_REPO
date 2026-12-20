#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
exec ../../../../robot_lab/.venv-isaacsim/bin/python -B d1_stairs.py demo "$@"
