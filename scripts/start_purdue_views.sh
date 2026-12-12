#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if ! grep -q '/flightdemo.slice/' /proc/self/cgroup; then
  exec bash "${ROOT}/scripts/run_memory_guard.sh" bash "${ROOT}/scripts/start_purdue_views.sh" "$@"
fi
cd "${ROOT}"
TASK_MODE="${PURDUE_TASK_MODE:-0}"
case "${TASK_MODE}" in 0|1) ;; *) echo "PURDUE_TASK_MODE 必须为 0 或 1" >&2; exit 2 ;; esac
MODEL="${PURDUE_VIEWS_MODEL:-x500_mono_cam}"
case "${MODEL}" in x500_mono_cam|x500_gimbal) ;; *) echo "未知的 Purdue 机型" >&2; exit 2 ;; esac
if [[ "${TASK_MODE}" == 1 && "${MODEL}" == x500_gimbal ]]; then
  export FLIGHT_PURDUE_GIMBAL_TASK=1
else
  unset FLIGHT_PURDUE_GIMBAL_TASK
fi
RUN="${PURDUE_VIEWS_DIR:-${ROOT}/artifacts/purdue/views_$(date -u +%Y%m%dT%H%M%S)}"
PORT="${PURDUE_VIEWS_PORT:-8767}"
mkdir -p "${RUN}/frames"
set +u
source /opt/ros/jazzy/setup.bash
source communication/install/setup.bash
set -u
if [[ "${TASK_MODE}" == 1 && -f .env ]]; then
  set -a
  source .env
  set +a
fi
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-104}"
export GZ_PARTITION="${GZ_PARTITION:-afa_purdue_views}"
export GZ_IP=127.0.0.1
export ROS_LOG_DIR="${RUN}/ros_logs"
export PYTHONPATH="${ROOT}/communication/install/autonomous_flight_agent/lib/python3.12/site-packages:${ROOT}/.venv/lib/python3.12/site-packages:${PYTHONPATH:-}"
export GZ_SIM_RESOURCE_PATH="${ROOT}/artifacts/purdue/magnetometer/models:${ROOT}/artifacts/purdue/models:${PX4_ROOT:-${HOME}/PX4-Autopilot}/Tools/simulation/gz/models${GZ_SIM_RESOURCE_PATH:+:${GZ_SIM_RESOURCE_PATH}}"
export GZ_SIM_SYSTEM_PLUGIN_PATH="${ROOT}/artifacts/purdue/magnetometer${GZ_SIM_SYSTEM_PLUGIN_PATH:+:${GZ_SIM_SYSTEM_PLUGIN_PATH}}"
if [[ "${TASK_MODE}" == 1 ]]; then
  [[ -n "${FLIGHT_LLM_API_KEY:-}" ]] || { echo "缺少模型配置，未启动任务环境" >&2; exit 1; }
  /usr/bin/python3 - <<'PYPREFLIGHT'
import os,sqlite3
from decimal import Decimal
from pathlib import Path
from ament_index_python.packages import get_package_prefix
root=Path.cwd()
site=Path(get_package_prefix('autonomous_flight_agent'))/'lib/python3.12/site-packages'
for name in ('agent/components/behavior_parser.py','agent/adapters/ros2/llm_node.py',
             'agent/entrypoints/ros_agent_srv.py','agent/workflows/human_session.py',
             'agent/components/prompt_builder.py','agent/components/planning_history.py',
             'agent/adapters/ros2/agent_node.py',
             'vehicle/components/navigation.py','vehicle/contracts/skill_model.py',
             'vehicle/contracts/world_state_model.py','vehicle/components/world_state_aggregator.py',
             'vehicle/adapters/ros2/flight_atomic_action_node.py','vehicle/workflows/flight_execution.py',
             'safety/workflows/execution_gate.py','behavior_executor/components/registry.py'):
    if (site/name).read_bytes()!=(root/name).read_bytes():
        raise SystemExit('安装副本未更新，请先重建 autonomous_flight_agent：'+name)
p=Path(os.environ.get('FLIGHT_LLM_BUDGET_DB',''))
if not p.is_absolute() or not p.is_file():
    raise SystemExit('预算账本无效；不创建或重置账本')
with sqlite3.connect(p.as_uri()+'?mode=ro',uri=True) as db:
    row=db.execute('SELECT spent_cny,pending FROM budget WHERE id=1').fetchone()
    if row is None or row[1]!=0 or not Decimal(row[0]).is_finite() or not 0<=Decimal(row[0])<=Decimal('.95'):
        raise SystemExit('预算不足或有未结算请求；未启动任务环境')
PYPREFLIGHT
fi
pids=()
cleanup() {
  local pid attempt
  for pid in "${pids[@]}"; do kill -TERM -- "-${pid}" 2>/dev/null || true; done
  for pid in "${pids[@]}"; do
    for ((attempt=0; attempt<30; attempt++)); do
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
  if [[ "${name}" == llm || "${name}" == inspect_target ]]; then
    setsid "$@" > "${RUN}/${name}.log" 2>&1 &
  else
    setsid env -u FLIGHT_LLM_API_KEY "$@" > "${RUN}/${name}.log" 2>&1 &
  fi
  pids+=("$!")
}
launch simulation bash simulation/scripts/start_simulation.sh --model "${MODEL}" --world purdue
DEADLINE=$((SECONDS + 120))
until grep -q 'Startup script returned successfully' "${RUN}/simulation.log"; do
  if ! kill -0 "${pids[0]}" 2>/dev/null || ((SECONDS >= DEADLINE)); then
    echo "校园启动失败，请检查 ${RUN}/simulation.log" >&2
    exit 1
  fi
  sleep 0.5
done
launch gui gz sim -g
WINDOW_ID=""
DEADLINE=$((SECONDS + 60))
while [[ -z "${WINDOW_ID}" ]] && ((SECONDS < DEADLINE)); do
  WINDOW_ID="$(/usr/bin/python3 - "${pids[1]}" <<'PYWINDOW'
import os,re,subprocess,sys
tree=subprocess.run(['xwininfo','-root','-tree'],text=True,capture_output=True)
for line in (tree.stdout.splitlines() if tree.returncode==0 else []):
    if '"Gazebo Sim"' not in line:
        continue
    window=line.split()[0]
    try:
        info=subprocess.check_output(['xprop','-id',window,'_NET_WM_PID'],text=True)
        match=re.search(r'= (\d+)',info)
        if match and os.getpgid(int(match[1]))==int(sys.argv[1]):
            print(window)
            break
    except (ProcessLookupError,subprocess.CalledProcessError):
        continue
PYWINDOW
)"
  sleep 0.5
done
[[ -n "${WINDOW_ID}" ]] || { echo "未找到 Gazebo Sim 窗口" >&2; exit 1; }
xprop -id "${WINDOW_ID}" WM_CLASS _NET_WM_PID WM_NAME > "${RUN}/gazebo_window.txt"
for attempt in {1..10}; do
  if gz service -s /gui/follow --reqtype gz.msgs.StringMsg --reptype gz.msgs.Boolean \
      --timeout 1000 --req "data: \"${MODEL}_0\"" > "${RUN}/gazebo_follow.log" 2>&1 \
      && grep -q '^data: true' "${RUN}/gazebo_follow.log"; then
    break
  fi
  sleep 0.5
done
if ! grep -q '^data: true' "${RUN}/gazebo_follow.log"; then
  echo "Gazebo 窗口未确认跟随 ${MODEL}_0，请检查 ${RUN}/gazebo_follow.log" >&2
fi
launch camera bash camera/scripts/start_camera_bridge.sh --world purdue --model "${MODEL}"
launch frames env PYTHONPATH="/usr/lib/python3/dist-packages:${PYTHONPATH}" /usr/bin/python3 operator_ui/live_frames.py --output-dir "${RUN}/frames" --gazebo-window-id "${WINDOW_ID}"
UI_ARGS=()
if [[ "${TASK_MODE}" == 1 ]]; then
  BIN="${ROOT}/communication/install/autonomous_flight_agent/lib/autonomous_flight_agent"
  mkdir -p "${RUN}/photos"
  launch map_query "${BIN}/resolve_poi_server" --catalog "${ROOT}/map/config/purdue_places.json"
  launch flight env FLIGHT_AGENT_TRACE_PATH="${RUN}/world.jsonl" "${BIN}/flight_atomic_action_server" \
    --safety-json "${ROOT}/configs/flight_safety.example.json" --trace-path "${RUN}/safety.jsonl"
  launch capture "${BIN}/capture_photo_server" --output-dir "${RUN}/photos"
  if [[ "${MODEL}" == x500_gimbal ]]; then
    launch inspect_target env PYTHONPATH="${ROOT}:${PYTHONPATH}" "${ROOT}/.venv/bin/python" \
      -m perception.entrypoints.inspect_target_service --photo-root "${RUN}/photos"
  else
    launch inspect env PYTHONPATH="/usr/lib/python3/dist-packages:${PYTHONPATH}" "${BIN}/inspect_image_server" --photo-root "${RUN}/photos"
  fi
  launch observation env FLIGHT_AGENT_TRACE_PATH="${RUN}/observation_world.jsonl" "${BIN}/observation_manager_node"
  launch sequence "${BIN}/sequence_executor"
  launch llm "${BIN}/llm_node"
  /usr/bin/python3 operator_ui/check_task_services.py --output "${RUN}/ready.json"
  UI_ARGS=(--live-dir "${RUN}")
fi
launch ui /usr/bin/python3 operator_ui/server.py --map-reference purdue --port "${PORT}" --frames-dir "${RUN}/frames" "${UI_ARGS[@]}"
echo "三框 UI：http://127.0.0.1:${PORT}"
echo "运行记录：${RUN}"
if [[ "${TASK_MODE}" == 1 ]]; then
  echo "校园任务服务已就绪；连接真实入口后才接收目标，每组动作仍须确认。"
else
  echo "只读校园地面演示，不启动 Agent，不解锁飞机。"
fi
wait -n "${pids[@]}"
echo "一个显示或仿真组件已退出，请检查 ${RUN}" >&2
exit 1
