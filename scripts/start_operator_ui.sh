#!/usr/bin/env bash
set -euo pipefail
TASK_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$TASK_ROOT"
set +u
source /opt/ros/jazzy/setup.bash
source communication/install/setup.bash
set -u
if [[ -f .env ]]; then
  set -a
  source .env
  set +a
fi
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-85}"
export PYTHONPATH="$PWD/communication/install/autonomous_flight_agent/lib/python3.12/site-packages:$PWD/.venv/lib/python3.12/site-packages:$PWD:/usr/lib/python3/dist-packages:${PYTHONPATH:-}"
exec .venv/bin/python operator_ui/server.py "$@"
