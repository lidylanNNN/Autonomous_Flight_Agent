#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT}"
set +u
source /opt/ros/jazzy/setup.bash
set -u
exec colcon --log-base communication/log build \
  --paths . communication/rosllm_srvs communication/px4_msgs \
    communication/px4_msgs_old communication/translation_node \
  --build-base communication/build --install-base communication/install "$@"
