#!/usr/bin/env bash
# Run from the repository root. Each output directory must be new.
set -euo pipefail
export YOLO_CONFIG_DIR="$PWD/logs/buoy_models/ultralytics"
export PYTHONPATH="$PWD/scripts:$PWD/.venv/semantic_packages:/home/ache/isaac-sim/exts/omni.isaac.ml_archive/pip_prebundle"
output_root="${1:-logs/buoy_review_$(date +%Y%m%d_%H%M%S)}"
if [[ -e "$output_root" ]]; then
  echo "Output exists: $output_root" >&2
  exit 1
fi
mkdir -p "$output_root"
/home/ache/isaac-sim/python.sh -u scripts/evaluate_buoy_adaptation.py \
  --capture logs/buoy_iteration_20261129/fresh_holdout \
  --dataset logs/buoy_iteration_20261129/fresh_dataset \
  --models docs/validation/buoy_iteration_20261129/provenance/fresh_models.json \
  --thresholds docs/validation/buoy_iteration_20261129/provenance/fresh_thresholds.json \
  --split test --output "$output_root/fresh_test"
/home/ache/isaac-sim/python.sh -u scripts/evaluate_buoy_regression.py \
  --dataset logs/semantic_dataset_lit \
  --models docs/validation/buoy_iteration_20261129/provenance/regression_models.json \
  --confidences 0.25 0.6 --output "$output_root/regression"

# Additional data collection (choose a new seed/output and predefine splits):
# /home/ache/isaac-sim/python.sh -u scripts/capture_buoy_detection.py \
#   --layouts 18 --seed 291232 --lamp-levels 0 250 1500 10000 \
#   --output logs/NEW_BUOY_CAPTURE
# Rebuild this iteration's dataset with historical train/val replay:
# /home/ache/isaac-sim/python.sh -u scripts/train_buoy_adaptation.py \
#   --kind prepare --dataset logs/NEW_BUOY_REPLAY_DATASET \
#   --capture logs/buoy_iteration_20261129/randomized logs/buoy_iteration_20261129/mixed_light \
#   --replay-dataset logs/semantic_dataset_lit
# Repeat the final training stage using the retained second-stage checkpoint:
# /home/ache/isaac-sim/python.sh -u scripts/train_buoy_adaptation.py \
#   --kind world --dataset logs/NEW_BUOY_REPLAY_DATASET \
#   --weights logs/buoy_iteration_20261129/world_v2/weights/best.pt \
#   --epochs 12 --output logs/NEW_BUOY_REPLAY_TRAIN
