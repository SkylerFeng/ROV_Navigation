#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/humble/setup.bash
localization_project=$(cd "$(dirname "$0")/.." && pwd)
source "$localization_project/scripts/localization_env.sh"
mkdir -p "$localization_project/logs/localization"
exec ros2 launch "$localization_project/scripts/localization.launch.py" "$@"
