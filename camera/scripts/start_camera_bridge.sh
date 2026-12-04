#!/usr/bin/env bash
set -euo pipefail

WORLD=default
if [[ $# -eq 1 && ( "$1" == "--help" || "$1" == "-h" ) ]]; then
  echo "Usage: $0 [--world default|baylands|purdue] (x500_mono_cam instance 0)"
  exit 0
elif [[ $# -eq 2 && "$1" == "--world" && ( "$2" == "default" || "$2" == "baylands" || "$2" == "purdue" ) ]]; then
  WORLD="$2"
elif [[ $# -ne 0 ]]; then
  echo "Usage: $0 [--world default|baylands|purdue]" >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 启动前进入项目共享内存限制组。
if ! grep -q '/flightdemo.slice/' /proc/self/cgroup; then
  exec bash "${SCRIPT_DIR}/../../scripts/run_memory_guard.sh" bash "${SCRIPT_DIR}/start_camera_bridge.sh" "$@"
fi
set +u
# shellcheck disable=SC1091
source /opt/ros/jazzy/setup.bash
set -u

for package in ros_gz_bridge sensor_msgs rosgraph_msgs; do
  ros2 pkg prefix "${package}" >/dev/null || {
    echo "Missing ROS package: ${package}" >&2
    exit 1
  }
done

echo "Bridging Gazebo ${WORLD}/x500_mono_cam_0 to /camera/image_raw, /camera/camera_info, /clock"
echo "Bridge startup does not imply valid images; verify actual messages."
if [[ "${WORLD}" == default ]]; then
  exec ros2 run ros_gz_bridge parameter_bridge --ros-args \
    -p "config_file:=${SCRIPT_DIR}/../config/camera_bridge.yaml"
fi
BRIDGE_CONFIG="$(mktemp /tmp/afa-camera-XXXXXX.yaml)"
trap 'rm -f "${BRIDGE_CONFIG}"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
sed "s@/world/default/@/world/${WORLD}/@g" "${SCRIPT_DIR}/../config/camera_bridge.yaml" > "${BRIDGE_CONFIG}"
ros2 run ros_gz_bridge parameter_bridge --ros-args -p "config_file:=${BRIDGE_CONFIG}"
