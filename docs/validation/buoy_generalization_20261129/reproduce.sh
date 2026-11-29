#!/usr/bin/env bash
# Run from the repository root. All outputs must be new directories.
set -euo pipefail
export YOLO_CONFIG_DIR="$PWD/logs/buoy_models/ultralytics"
export PYTHONPATH="$PWD/scripts:$PWD/.venv/semantic_packages:/home/ache/isaac-sim/exts/omni.isaac.ml_archive/pip_prebundle"
review_root="${1:-logs/buoy_generalization_review_$(date +%Y%m%d_%H%M%S)}"
evidence=docs/validation/buoy_generalization_20261129
original=logs/buoy_generalization_20261129
if [[ -e "$review_root" ]]; then
  echo "Output exists: $review_root" >&2
  exit 1
fi
if [[ ! -f "$original/novel_capture/annotations.json" ]]; then
  echo "Original local captures and model files are required under $original" >&2
  exit 1
fi
mkdir -p "$review_root"
for model_name in project_yolo11n adapted_yolo11n world_pretrained world_replay; do
  /home/ache/isaac-sim/python.sh -u scripts/evaluate_buoy_adaptation.py \
    --capture "$original/novel_capture" --dataset "$evidence/simulation" \
    --models "$original/$model_name.json" \
    --thresholds "$evidence/provenance/thresholds.json" \
    --split test --output "$review_root/novel_$model_name"
done
/home/ache/isaac-sim/python.sh -u scripts/evaluate_buoy_adaptation.py \
  --capture "$original/real_photos" --dataset "$original/real_dataset" \
  --models "$evidence/provenance/models.json" \
  --thresholds "$evidence/provenance/thresholds.json" \
  --split test --output "$review_root/real_corrected"
/home/ache/isaac-sim/python.sh -u scripts/evaluate_buoy_photo_probe.py \
  --photos "$evidence/real/images" --ids photo03 photo09 photo10 \
  --models "$evidence/provenance/models.json" --output "$review_root/qualitative"

# Re-render only into a NEW path (image bytes may differ with renderer state):
# /home/ache/isaac-sim/python.sh -u scripts/capture_buoy_detection.py \
#   --buoy-set novel --layouts 6 --seed 291301 --paired-lighting \
#   --lamp-levels 0 250 1500 10000 --output logs/NEW_NOVEL_CAPTURE
# Full 360 images, adapted YOLO and pretrained World weights remain in logs.
# The final adapted World checkpoint is retained under artifacts/detectors.
