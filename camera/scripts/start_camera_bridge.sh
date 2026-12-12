#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: $0 [--world default|baylands|purdue] [--model x500_mono_cam|x500_gimbal]"
}

WORLD=default
MODEL=x500_mono_cam
ORIGINAL_ARGS=("$@")
while [[ $# -gt 0 ]]; do
  case "$1" in
    --help|-h) usage; exit 0 ;;
    --world|--model)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      if [[ "$1" == --world ]]; then WORLD="$2"; else MODEL="$2"; fi
      shift 2 ;;
    *) usage >&2; exit 2 ;;
  esac
done
case "${WORLD}" in default|baylands|purdue) ;; *) usage >&2; exit 2 ;; esac
case "${MODEL}" in
  x500_mono_cam) SENSOR=imager ;;
  x500_gimbal)
    [[ "${WORLD}" == purdue ]] || { usage >&2; exit 2; }
    SENSOR=camera ;;
  *) usage >&2; exit 2 ;;
esac

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 启动前进入项目共享内存限制组。
if ! grep -q '/flightdemo.slice/' /proc/self/cgroup; then
  exec bash "${SCRIPT_DIR}/../../scripts/run_memory_guard.sh" bash "${SCRIPT_DIR}/start_camera_bridge.sh" "${ORIGINAL_ARGS[@]}"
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

echo "Bridging Gazebo ${WORLD}/${MODEL}_0 to /camera/image_raw, /camera/camera_info, /clock"
echo "Bridge startup does not imply valid images; verify actual messages."
if [[ "${WORLD}" == default ]]; then
  exec ros2 run ros_gz_bridge parameter_bridge --ros-args \
    -p "config_file:=${SCRIPT_DIR}/../config/camera_bridge.yaml"
fi
BRIDGE_CONFIG="$(mktemp /tmp/afa-camera-XXXXXX.yaml)"
trap 'rm -f "${BRIDGE_CONFIG}"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
sed -e "s@/world/default/@/world/${WORLD}/@g" \
    -e "s@/x500_mono_cam_0/link/camera_link/sensor/imager/@/${MODEL}_0/link/camera_link/sensor/${SENSOR}/@g" "${SCRIPT_DIR}/../config/camera_bridge.yaml" > "${BRIDGE_CONFIG}"
ros2 run ros_gz_bridge parameter_bridge --ros-args -p "config_file:=${BRIDGE_CONFIG}"
