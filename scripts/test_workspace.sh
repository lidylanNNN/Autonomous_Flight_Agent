#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT}"
set +u
source /opt/ros/jazzy/setup.bash
source communication/install/setup.bash
set -u
# pytest 与 ROS launch_testing 的自动插件接口不匹配；这里显式运行普通 pytest。
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
if [[ -n "${TEST_TEMP_CLEAN_INSTALL:-}" ]]; then
  export PYTHONPATH="${PYTHONPATH:-}:${ROOT}/.venv/lib/python3.12/site-packages"
  cd /tmp
else
  export PYTHONPATH="${ROOT}:${PYTHONPATH:-}:${ROOT}/.venv/lib/python3.12/site-packages"
fi
export ROS_LOG_DIR="${ROS_LOG_DIR:-${ROOT}/artifacts/refactor/ros_logs}"
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-93}"
# 核对冻结 HOG 时使用系统 OpenCV/NumPy；其他依赖仍取项目环境。
exec /usr/bin/python3 -c '
import typing_extensions
import sys
sys.path.insert(0, "/usr/lib/python3/dist-packages")
import numpy
import cv2
sys.path.pop(0)
import pytest
raise SystemExit(pytest.main(sys.argv[1:]))
' "$@"
