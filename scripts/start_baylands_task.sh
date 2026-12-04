#!/usr/bin/env bash
set -euo pipefail

# 唯一目标：装配已有 Agent 服务与 Baylands 地理地图；启动本身不提交飞行任务。
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT}"
# 启动前进入项目共享内存限制组。
if ! grep -q '/flightdemo.slice/' /proc/self/cgroup; then
  exec bash "${ROOT}/scripts/run_memory_guard.sh" bash "${ROOT}/scripts/start_baylands_task.sh" "$@"
fi
PORT="${BAYLANDS_UI_PORT:-8766}"
RUN="${BAYLANDS_RUN_DIR:-${ROOT}/artifacts/baylands/sessions/$(date -u +%Y%m%dT%H%M%S%NZ)}"
mkdir -p "${RUN}"
set +u
source /opt/ros/jazzy/setup.bash
source communication/install/setup.bash
set -u
if [[ -f .env ]]; then
  set -a
  source .env
  set +a
fi
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-89}"
export GZ_PARTITION="${GZ_PARTITION:-afa_baylands_task}"
export ROS_LOG_DIR="${RUN}/ros_logs"
export PYTHONPATH="${ROOT}/communication/install/autonomous_flight_agent/lib/python3.12/site-packages:${ROOT}/.venv/lib/python3.12/site-packages:${ROOT}:/usr/lib/python3/dist-packages:${PYTHONPATH:-}"
export GZ_SIM_RESOURCE_PATH="${ROOT}/configs/m6/models${GZ_SIM_RESOURCE_PATH:+:${GZ_SIM_RESOURCE_PATH}}"
unset PX4_GZ_MODEL_NAME
/usr/bin/env PYTHONPATH="/usr/lib/python3/dist-packages:${PYTHONPATH}" /usr/bin/python3 -c \
  'from perception.components.detector import create_detector; create_detector()'
/usr/bin/python3 simulation/scripts/prepare_baylands.py > "${RUN}/preparation.json"
if pgrep -x px4 >/dev/null || pgrep -x MicroXRCEAgent >/dev/null; then
  echo "已有 PX4/XRCE 实例；请先结束原仿真，不启动第二套任务环境。" >&2
  exit 1
fi
pids=()
cleanup() {
  local pid attempt
  # 非交互后台进程可能继承 SIGINT 忽略状态；先 TERM 所有本轮进程组。
  for pid in "${pids[@]}"; do
    kill -TERM -- "-${pid}" 2>/dev/null || true
  done
  for pid in "${pids[@]}"; do
    for ((attempt=0; attempt<100; attempt++)); do
      kill -0 -- "-${pid}" 2>/dev/null || break
      sleep 0.1
    done
    kill -KILL -- "-${pid}" 2>/dev/null || true
    wait "${pid}" 2>/dev/null || true
  done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
launch() {
  local name="$1"
  shift
  if [[ "${name}" == llm ]]; then
    setsid "$@" > "${RUN}/${name}.log" 2>&1 &
  else
    setsid env -u FLIGHT_LLM_API_KEY "$@" > "${RUN}/${name}.log" 2>&1 &
  fi
  pids+=("$!")
}
launch simulation simulation/scripts/start_simulation.sh --model x500_mono_cam --world baylands
DEADLINE=$((SECONDS + 120))
while ! grep -q 'Startup script returned successfully' "${RUN}/simulation.log"; do
  if ! kill -0 "${pids[0]}" 2>/dev/null || (( SECONDS >= DEADLINE )); then
    echo "Baylands/PX4 启动未完成，请检查 ${RUN}/simulation.log" >&2
    exit 1
  fi
  sleep 0.5
done
# 相机桥提前创建 clock 话题会被冻结 PX4 误认为世界已存在，必须在仿真就绪后启动。
launch camera_bridge camera/scripts/start_camera_bridge.sh --world baylands
launch map_state /usr/bin/python3 operator_ui/map_state.py --output "${RUN}/map_state.json"
launch map_query communication/install/autonomous_flight_agent/lib/autonomous_flight_agent/resolve_poi_server
FLIGHT_AGENT_TRACE_PATH="${RUN}/world.jsonl" launch flight \
  communication/install/autonomous_flight_agent/lib/autonomous_flight_agent/flight_atomic_action_server \
  --safety-json "${ROOT}/configs/flight_safety.example.json" --trace-path "${RUN}/safety.jsonl"
mkdir -p "${RUN}/photos"
launch capture communication/install/autonomous_flight_agent/lib/autonomous_flight_agent/capture_photo_server --output-dir "${RUN}/photos"
launch inspect env PYTHONPATH="/usr/lib/python3/dist-packages:${PYTHONPATH}" \
  communication/install/autonomous_flight_agent/lib/autonomous_flight_agent/inspect_image_server --photo-root "${RUN}/photos"
launch observation communication/install/autonomous_flight_agent/lib/autonomous_flight_agent/observation_manager_node
launch sequence communication/install/autonomous_flight_agent/lib/autonomous_flight_agent/sequence_executor
launch llm communication/install/autonomous_flight_agent/lib/autonomous_flight_agent/llm_node
launch ui .venv/bin/python operator_ui/server.py --port "${PORT}" --live-dir "${RUN}" --map-state "${RUN}/map_state.json"
echo "Baylands task UI: http://127.0.0.1:${PORT}"
echo "Run records: ${RUN}"
echo "启动不提交任务；先等待 GPS，再填写指令、确认地图标记并发送。"
wait -n "${pids[@]}"
echo "一个运行组件已退出，请检查上述目录中的日志。" >&2
exit 1
