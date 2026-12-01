#!/usr/bin/env bash
# Run from the repository root. Uses the archived candidate and holdout images.
set -euo pipefail
export YOLO_CONFIG_DIR="$PWD/logs/buoy_models/ultralytics"
export PYTHONPATH="$PWD/scripts:$PWD/.venv/semantic_packages:/home/ache/isaac-sim/exts/omni.isaac.ml_archive/pip_prebundle"
output_dir="${1:-logs/buoy_candidate_review_$(date +%Y%m%d_%H%M%S)}"
/home/ache/isaac-sim/python.sh -u scripts/evaluate_buoy_adaptation.py \
  --capture docs/validation/buoy_iteration_20261129/captures/fresh_holdout \
  --dataset docs/validation/buoy_iteration_20261129/datasets/fresh_dataset \
  --models artifacts/detectors/buoy_world_20261129/models.json \
  --thresholds artifacts/detectors/buoy_world_20261129/thresholds.json \
  --split test --output "$output_dir"
