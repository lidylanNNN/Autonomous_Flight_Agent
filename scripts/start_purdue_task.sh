#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PURDUE_TASK_MODE=1
export PURDUE_VIEWS_DIR="${PURDUE_TASK_RUN_DIR:-${ROOT}/artifacts/purdue/tasks/$(date -u +%Y%m%dT%H%M%S)}"
export PURDUE_VIEWS_PORT="${PURDUE_TASK_UI_PORT:-8767}"
exec bash "${ROOT}/scripts/start_purdue_views.sh" "$@"
