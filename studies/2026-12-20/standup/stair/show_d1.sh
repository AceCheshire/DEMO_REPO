#!/usr/bin/env bash
# Explicit manual viewer; never invoked by configuration, checks or training.
set -euo pipefail
d1_workflow="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$d1_workflow"
if [[ $# -lt 4 ]]; then
    echo "Usage: bash show_d1.sh CHECKPOINT LOWER_LANDING_M DELAY_MIN_MS DELAY_MAX_MS [extra arguments]" >&2
    echo "stair_prep additionally needs --passive-pose-rad Q[12] --passive-base-height-m METERS" >&2
    exit 2
fi
d1_checkpoint="$1"
d1_lower_landing="$2"
d1_delay_min="$3"
d1_delay_max="$4"
shift 4
if [[ ! -f "$d1_checkpoint" ]]; then
    echo "Checkpoint is missing: $d1_checkpoint" >&2
    exit 1
fi
exec ../../../../robot_lab/.venv-isaacsim/bin/python -B d1_stairs.py demo \
    --device cuda:0 --profile mission --payload-kg 0 \
    --lower-landing-m "$d1_lower_landing" --actuator-delay-ms "$d1_delay_min" "$d1_delay_max" \
    --checkpoint "$d1_checkpoint" --output "$d1_workflow/.runtime/demo" \
    --episodes 10 --gait-metrics "$@"
