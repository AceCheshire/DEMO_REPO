#!/usr/bin/env bash
# Sequential GPU ownership. Each workflow validates in-process before its first update.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
export D1_TRAIN_DESKTOP_NOTIFICATIONS=1
export PYTHONDONTWRITEBYTECODE=1
for workflow in stair_prep stair; do
    mkdir -p "$workflow/.runtime"
    ../../../robot_lab/.venv-isaacsim/bin/python -B -u "$workflow/d1_stairs.py" train > "$workflow/.runtime/train.log" 2>&1
done
