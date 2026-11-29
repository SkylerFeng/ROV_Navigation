#!/usr/bin/env bash
# Repository-root entrypoint; offline only, no simulation or network calls.
set -euo pipefail
review_root="${1:-logs/mission_archive_review_$(date +%Y%m%d_%H%M%S)}"
if [[ -e "$review_root" ]]; then
  echo "Choose a new output directory: $review_root" >&2
  exit 1
fi
mkdir -p "$review_root"
for mission_run in rule_yellow_red_v1 qwen_yellow_red_yellow_v2 qwen_yellow_red_yellow_v5 qwen_yellow_pipe_box_pipe_v6 missing_middle_v7; do
  python3 scripts/analyze_semantic_mission.py \
    "docs/validation/semantic_mission_20261129/$mission_run" \
    --output "$review_root/$mission_run"
done
