#!/usr/bin/env bash
# Source after Humble. Supports system installation or user-local extracted debs.
localization_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
localization_deps=${ROV_LOCALIZATION_DEPS:-$localization_root/logs/localization_deps/root}
if [ -d "$localization_deps/opt/ros/humble" ]; then
  export AMENT_PREFIX_PATH="$localization_deps/opt/ros/humble${AMENT_PREFIX_PATH:+:$AMENT_PREFIX_PATH}"
  export LD_LIBRARY_PATH="$localization_deps/opt/ros/humble/lib/x86_64-linux-gnu:$localization_deps/opt/ros/humble/lib:$localization_deps/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  export PYTHONPATH="$localization_deps/opt/ros/humble/local/lib/python3.10/dist-packages${PYTHONPATH:+:$PYTHONPATH}"
fi
export OMP_NUM_THREADS=${OMP_NUM_THREADS:-2}
