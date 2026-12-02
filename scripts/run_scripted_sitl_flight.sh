#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_PYTHON="${PROJECT_ROOT}/.venv/bin/python"
ENTRYPOINT="${PROJECT_ROOT}/communication/install/autonomous_flight_agent/lib/autonomous_flight_agent/m3_scripted_flight"

[[ -x "${VENV_PYTHON}" ]] || {
  echo "Project virtual environment not found: ${VENV_PYTHON}" >&2
  exit 1
}
[[ -x "${ENTRYPOINT}" ]] || {
  echo "ROS 2 workspace is not built; missing ${ENTRYPOINT}" >&2
  exit 1
}

set +u
# shellcheck disable=SC1091
source /opt/ros/jazzy/setup.bash
# shellcheck disable=SC1091
source "${PROJECT_ROOT}/communication/install/setup.bash"
set -u

venv_site_packages="$(
  "${VENV_PYTHON}" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])'
)"
export PYTHONPATH="${venv_site_packages}:${PROJECT_ROOT}:${PYTHONPATH:-}"
export FLIGHT_AGENT_TRACE_PATH="${FLIGHT_AGENT_TRACE_PATH:-${PROJECT_ROOT}/artifacts/m3_scripted_world_state.jsonl}"

exec "${ENTRYPOINT}" --set-home-to-current "$@"
