#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if ! grep -q '/flightdemo.slice/' /proc/self/cgroup; then
  exec bash "${ROOT}/scripts/run_memory_guard.sh" bash "${ROOT}/scripts/start_purdue_views.sh" "$@"
fi
cd "${ROOT}"
RUN="${PURDUE_VIEWS_DIR:-${ROOT}/artifacts/purdue/views_$(date -u +%Y%m%dT%H%M%S)}"
PORT="${PURDUE_VIEWS_PORT:-8767}"
mkdir -p "${RUN}/frames"
set +u
source /opt/ros/jazzy/setup.bash
source communication/install/setup.bash
set -u
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-104}"
export GZ_PARTITION="${GZ_PARTITION:-afa_purdue_views}"
export GZ_IP=127.0.0.1
export ROS_LOG_DIR="${RUN}/ros_logs"
export PYTHONPATH="/usr/lib/python3/dist-packages:${PYTHONPATH:-}"
export GZ_SIM_RESOURCE_PATH="${ROOT}/artifacts/purdue/magnetometer/models:${ROOT}/artifacts/purdue/models:${PX4_ROOT:-${HOME}/PX4-Autopilot}/Tools/simulation/gz/models${GZ_SIM_RESOURCE_PATH:+:${GZ_SIM_RESOURCE_PATH}}"
export GZ_SIM_SYSTEM_PLUGIN_PATH="${ROOT}/artifacts/purdue/magnetometer${GZ_SIM_SYSTEM_PLUGIN_PATH:+:${GZ_SIM_SYSTEM_PLUGIN_PATH}}"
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
  setsid env -u FLIGHT_LLM_API_KEY "$@" > "${RUN}/${name}.log" 2>&1 &
  pids+=("$!")
}
launch simulation bash simulation/scripts/start_simulation.sh --model x500_mono_cam --world purdue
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
for line in subprocess.check_output(['xwininfo','-root','-tree'],text=True).splitlines():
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
launch camera bash camera/scripts/start_camera_bridge.sh --world purdue
launch frames /usr/bin/python3 operator_ui/live_frames.py --output-dir "${RUN}/frames" --gazebo-window-id "${WINDOW_ID}"
launch ui /usr/bin/python3 operator_ui/server.py --port "${PORT}" --frames-dir "${RUN}/frames"
echo "三框 UI：http://127.0.0.1:${PORT}"
echo "运行记录：${RUN}"
echo "只读校园地面演示，不启动 Agent，不解锁飞机。"
wait -n "${pids[@]}"
echo "一个显示或仿真组件已退出，请检查 ${RUN}" >&2
exit 1
