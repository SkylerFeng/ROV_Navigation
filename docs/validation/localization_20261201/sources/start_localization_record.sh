#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/humble/setup.bash
localization_project=$(cd "$(dirname "$0")/.." && pwd)
source "$localization_project/scripts/localization_env.sh"
exec python3 "$localization_project/scripts/localization_record.py" "$@"
