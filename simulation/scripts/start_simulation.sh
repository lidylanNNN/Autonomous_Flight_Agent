#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: $0 [--model x500|x500_mono_cam|x500_gimbal] [--world default|m7-warehouse|baylands|purdue]"
}

SIM_ORIGINAL_ARGS=("$@")
SIM_MODEL="x500"
SIM_WORLD="default"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --help|-h) usage; exit 0 ;;
    --model|--world)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      if [[ "$1" == "--model" ]]; then SIM_MODEL="$2"; else SIM_WORLD="$2"; fi
      shift 2 ;;
    *) usage >&2; exit 2 ;;
  esac
done
case "${SIM_MODEL}" in x500|x500_mono_cam|x500_gimbal) ;; *) usage >&2; exit 2 ;; esac
case "${SIM_WORLD}" in default|m7-warehouse|baylands|purdue) ;; *) usage >&2; exit 2 ;; esac
if [[ ( "${SIM_WORLD}" == "m7-warehouse" && "${SIM_MODEL}" != "x500_mono_cam" ) ||
      ( "${SIM_WORLD}" == "purdue" && "${SIM_MODEL}" == "x500" ) ||
      ( "${SIM_MODEL}" == "x500_gimbal" && "${SIM_WORLD}" != "purdue" ) ]]; then
  echo "Unsupported combination: ${SIM_WORLD}/${SIM_MODEL}" >&2
  exit 2
fi
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# 启动前进入项目共享内存限制组。
if ! grep -q '/flightdemo.slice/' /proc/self/cgroup; then
  exec bash "${PROJECT_ROOT}/scripts/run_memory_guard.sh" bash "${PROJECT_ROOT}/simulation/scripts/start_simulation.sh" "${SIM_ORIGINAL_ARGS[@]}"
fi

PX4_ROOT="${PX4_ROOT:-${HOME}/PX4-Autopilot}"
AGENT_BIN="${XRCE_AGENT_BIN:-${HOME}/.local/bin/MicroXRCEAgent}"
XRCE_PORT="${XRCE_PORT:-8888}"
PX4_PARAM_BIN="${PX4_ROOT}/build/px4_sitl_default/bin/px4-param"
PX4_ROOTFS="${PX4_ROOT}/build/px4_sitl_default/rootfs"
PX4_ARGS=()

[[ -x "${AGENT_BIN}" ]] || { echo "MicroXRCEAgent not found: ${AGENT_BIN}" >&2; exit 1; }
[[ -d "${PX4_ROOT}" ]] || { echo "PX4 source not found: ${PX4_ROOT}" >&2; exit 1; }

cleanup() {
  stop_group "${PX4_PID:-}"
  stop_group "${AGENT_PID:-}"
  stop_group "${WORLD_PID:-}"
}

stop_group() {
  local pid="$1" signal attempt
  [[ -n "${pid}" ]] || return 0
  for signal in INT TERM KILL; do
    kill -"${signal}" -- "-${pid}" 2>/dev/null || break
    for ((attempt=0; attempt<10; attempt++)); do
      kill -0 -- "-${pid}" 2>/dev/null || break
      sleep 0.1
    done
  done
  wait "${pid}" 2>/dev/null || true
}

start_purdue() {
  local prepared scene reply deadline existing_topics magnetic
  local scene_mode="${PURDUE_SCENE:-empty}"
  case "${scene_mode}" in
    empty|roof|ground) ;;
    *) echo "Invalid PURDUE_SCENE: ${scene_mode}" >&2; return 1 ;;
  esac
  prepared="$(/usr/bin/python3 "${PROJECT_ROOT}/simulation/scripts/prepare_purdue.py")"
  if pgrep -x px4 >/dev/null || pgrep -x MicroXRCEAgent >/dev/null; then
    echo "Existing PX4/XRCE instance; refusing to start Purdue" >&2
    return 1
  fi
  existing_topics="$(timeout 5 gz topic -l)"
  if grep -q '^/world/' <<<"${existing_topics}"; then
    echo "Existing Gazebo world in current partition; refusing to attach Purdue" >&2
    return 1
  fi
  magnetic="$(/usr/bin/python3 "${PROJECT_ROOT}/simulation/scripts/prepare_purdue_magnetometer.py")"
  mapfile -t magnetic_args < <(/usr/bin/python3 -c '
import json,sys
p=json.load(sys.stdin)
for key in ("plugin_path", "model_path", "rootfs"): print(p[key])
' <<<"${magnetic}")
  [[ "${#magnetic_args[@]}" -eq 3 ]] || return 1
  PX4_ROOTFS="${magnetic_args[2]}"
  if [[ "${SIM_MODEL}" == "x500_gimbal" ]]; then
    PX4_ROOTFS+="__gimbal"
    mkdir -p "${PX4_ROOTFS}"
  fi
  PX4_ARGS=(-w "${PX4_ROOTFS}" "${PX4_ROOT}/build/px4_sitl_default/etc")
  mapfile -t purdue_args < <(/usr/bin/python3 -c '
import json, math, pathlib, sys, xml.etree.ElementTree as ET
p = json.load(sys.stdin)
x, y, z, r, pitch, yaw = map(float, p["spawn_pose"].split(","))
cr, sr = math.cos(r/2), math.sin(r/2)
cp, sp = math.cos(pitch/2), math.sin(pitch/2)
cy, sy = math.cos(yaw/2), math.sin(yaw/2)
qx, qy = sr*cp*cy-cr*sp*sy, cr*sp*cy+sr*cp*sy
qz, qw = cr*cp*sy-sr*sp*cy, cr*cp*cy+sr*sp*sy
name = sys.argv[2]
model = pathlib.Path(sys.argv[1]) / "Tools/simulation/gz/models" / name / "model.sdf"
if name == "x500_gimbal":
    tree = ET.parse(model)
    plugin = ET.SubElement(tree.getroot().find("model"), "plugin", {
        "filename": "gz-sim-joint-state-publisher-system",
        "name": "gz::sim::systems::JointStatePublisher",
    })
    ET.SubElement(plugin, "joint_name").text = "cgo3_camera_joint"
    ET.SubElement(plugin, "joint_name").text = "cgo3_vertical_arm_joint"
    ET.SubElement(plugin, "topic").text = "/afa/purdue/gimbal_pitch_state"
    model = pathlib.Path(sys.argv[3]) / "x500_gimbal_feedback.sdf"
    tree.write(model, encoding="unicode")
print(p["world_path"]); print(p["resource_path"])
print("sdf_filename: " + json.dumps(str(model)) + " name: " + json.dumps(name + "_0") + " allow_renaming: false "
      + f"pose: {{position: {{x: {x} y: {y} z: {z}}} orientation: {{x: {qx} y: {qy} z: {qz} w: {qw}}}}}")
' "${PX4_ROOT}" "${SIM_MODEL}" "${PX4_ROOTFS}" <<<"${prepared}")
  [[ "${#purdue_args[@]}" -eq 3 ]] || { echo "Invalid Purdue startup configuration" >&2; return 1; }
  export GZ_SIM_RESOURCE_PATH="${magnetic_args[1]}:${purdue_args[1]}:${PX4_ROOT}/Tools/simulation/gz/models${GZ_SIM_RESOURCE_PATH:+:${GZ_SIM_RESOURCE_PATH}}"
  export GZ_SIM_SYSTEM_PLUGIN_PATH="${magnetic_args[0]}:${PX4_ROOT}/build/px4_sitl_default/src/modules/simulation/gz_plugins${GZ_SIM_SYSTEM_PLUGIN_PATH:+:${GZ_SIM_SYSTEM_PLUGIN_PATH}}"
  export PX4_GZ_STANDALONE=1 PX4_GZ_WORLD=purdue PX4_GZ_MODEL_NAME="${SIM_MODEL}_0"
  echo "Purdue preparation: ${prepared}"
  setsid gz sim -r -s "${purdue_args[0]}" &
  WORLD_PID=$!
  deadline=$((SECONDS + 45))
  while (( SECONDS < deadline )); do
    kill -0 "${WORLD_PID}" 2>/dev/null || { echo "Purdue exited before ready" >&2; return 1; }
    scene="$(timeout 6 gz service -s /world/purdue/scene/info --reqtype gz.msgs.Empty \
      --reptype gz.msgs.Scene --timeout 5000 --req '' 2>/dev/null)" || continue
    if grep -Fqx '  name: "campus"' <<<"${scene}" && timeout 5 gz topic -l | grep -qx /world/purdue/clock; then
      reply="$(gz service -s /world/purdue/create --reqtype gz.msgs.EntityFactory \
        --reptype gz.msgs.Boolean --timeout 5000 --req "${purdue_args[2]}")"
      grep -qx 'data: true' <<<"${reply}" || { echo "Purdue vehicle creation failed" >&2; return 1; }
      /usr/bin/python3 "${PROJECT_ROOT}/simulation/scripts/configure_purdue_scene.py" "${scene_mode}"
      echo "Purdue world ready; vehicle created with configured full pose"
      return 0
    fi
    sleep 0.2
  done
  echo "Purdue readiness timeout" >&2
  return 1
}

start_warehouse() {
  local prepared scene entity ready deadline existing_topics
  prepared="$(/usr/bin/python3 "${PROJECT_ROOT}/simulation/scripts/prepare_m7_warehouse.py")"
  if pgrep -x px4 >/dev/null || pgrep -x MicroXRCEAgent >/dev/null; then
    echo "Existing PX4/XRCE instance; refusing to start warehouse" >&2
    return 1
  fi
  existing_topics="$(timeout 5 gz topic -l)"
  if grep -q '^/world/' <<<"${existing_topics}"; then
    echo "Existing Gazebo world in current partition; refusing to attach" >&2
    return 1
  fi
  mapfile -t warehouse_args < <(/usr/bin/python3 -c '
import json, sys
p = json.load(sys.stdin)
print(p["world_path"]); print(p["resource_path"]); print(p["spawn_pose"])
print("\n".join(p["required_entities"]))' <<<"${prepared}")
  export GZ_SIM_RESOURCE_PATH="${warehouse_args[1]}${GZ_SIM_RESOURCE_PATH:+:${GZ_SIM_RESOURCE_PATH}}"
  export GZ_SIM_SYSTEM_PLUGIN_PATH="${PX4_ROOT}/build/px4_sitl_default/src/modules/simulation/gz_plugins${GZ_SIM_SYSTEM_PLUGIN_PATH:+:${GZ_SIM_SYSTEM_PLUGIN_PATH}}"
  export GZ_SIM_SERVER_CONFIG_PATH="${PX4_ROOT}/src/modules/simulation/gz_bridge/server.config"
  export PX4_GZ_MODELS="${PX4_ROOT}/Tools/simulation/gz/models"
  export PX4_GZ_MODEL_POSE="${warehouse_args[2]}"
  GZ_FUEL_CACHE_PATH="$(dirname "${warehouse_args[0]}")/fuel_cache"
  export GZ_FUEL_CACHE_PATH
  mkdir -p "${GZ_FUEL_CACHE_PATH}"
  echo "Warehouse preparation: ${prepared}"
  setsid gz sim -r -s "${warehouse_args[0]}" &
  WORLD_PID=$!
  deadline=$((SECONDS + 35))
  while (( SECONDS < deadline )); do
    kill -0 "${WORLD_PID}" 2>/dev/null || { echo "Warehouse exited before ready" >&2; return 1; }
    scene="$(timeout 6 gz service -s /world/default/scene/info --reqtype gz.msgs.Empty \
      --reptype gz.msgs.Scene --timeout 5000 --req '' 2>/dev/null)" || continue
    ready=true
    for entity in "${warehouse_args[@]:3}"; do
      grep -Fqx "  name: \"${entity}\"" <<<"${scene}" || { ready=false; break; }
    done
    if [[ "${ready}" == true ]] && timeout 5 gz topic -l | grep -qx /world/default/clock; then
      echo "M7 warehouse world ready (default; required entities verified)"
      return 0
    fi
    sleep 0.2
  done
  echo "Warehouse readiness timeout" >&2
  return 1
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
if [[ "${SIM_WORLD}" == "m7-warehouse" ]]; then
  start_warehouse
elif [[ "${SIM_WORLD}" == "purdue" ]]; then
  start_purdue
elif [[ "${SIM_WORLD}" == "baylands" ]]; then
  prepared="$(/usr/bin/python3 "${PROJECT_ROOT}/simulation/scripts/prepare_baylands.py")"
  if pgrep -x px4 >/dev/null || pgrep -x MicroXRCEAgent >/dev/null; then
    echo "Existing PX4/XRCE instance; refusing to start Baylands" >&2
    exit 1
  fi
  existing_topics="$(timeout 5 gz topic -l)"
  if grep -q '^/world/' <<<"${existing_topics}"; then
    echo "Existing Gazebo world; refusing to attach Baylands" >&2
    exit 1
  fi
  plugin_path="$(bash "${PROJECT_ROOT}/simulation/scripts/build_gstreamer_plugin.sh")"
  export GZ_SIM_SYSTEM_PLUGIN_PATH="${plugin_path}${GZ_SIM_SYSTEM_PLUGIN_PATH:+:${GZ_SIM_SYSTEM_PLUGIN_PATH}}"
  export PX4_GZ_WORLD=baylands
  export PX4_GZ_MODEL_POSE="0,0,0.2"
  export GZ_FUEL_CACHE_PATH="${PROJECT_ROOT}/artifacts/baylands/fuel_cache"
  export GZ_SIM_RESOURCE_PATH="${PROJECT_ROOT}/artifacts/baylands/models${GZ_SIM_RESOURCE_PATH:+:${GZ_SIM_RESOURCE_PATH}}"
  echo "Baylands preparation: ${prepared}"
fi

configure_headless_sitl() {
  for _ in {1..120}; do
    if (cd "${PX4_ROOTFS}" && "${PX4_PARAM_BIN}" set NAV_DLL_ACT 0) \
      >/dev/null 2>&1; then
      echo "PX4 headless profile: NAV_DLL_ACT=0"
      return
    fi
    if ! kill -0 "${PX4_PID}" 2>/dev/null; then
      echo "PX4 SITL exited before headless parameter setup" >&2
      return 1
    fi
    sleep 1
  done
  echo "PX4 SITL did not become ready for headless parameter setup" >&2
  return 1
}

LD_LIBRARY_PATH="${HOME}/.local/lib:${LD_LIBRARY_PATH:-}" \
  setsid "${AGENT_BIN}" udp4 -p "${XRCE_PORT}" &
AGENT_PID=$!
sleep 2
kill -0 "${AGENT_PID}"
cd "${PX4_ROOT}"
echo "PX4 simulation model: ${SIM_MODEL} (HEADLESS=1)"
make px4_sitl
# Bash 后台命令可能从 /dev/null 读取；冻结 PX4 的 pxh 会在 EOF 时忙循环。
# 复用 gz_<model> 目标的环境，以 -d 禁用本地 pxh，保留飞控日志和信号退出。
PX4_SIM_MODEL="gz_${SIM_MODEL}" GZ_IP=127.0.0.1 HEADLESS=1 \
  setsid "${PX4_ROOT}/build/px4_sitl_default/bin/px4" -d "${PX4_ARGS[@]}" &
PX4_PID=$!
configure_headless_sitl
echo "PX4 SITL process started; verify ground state and camera before use."
if [[ "${SIM_WORLD}" == "m7-warehouse" || "${SIM_WORLD}" == "purdue" ]]; then
  wait -n "${PX4_PID}" "${AGENT_PID}" "${WORLD_PID}"
  echo "${SIM_WORLD} subprocess exited" >&2
  exit 1
fi
wait "${PX4_PID}"
