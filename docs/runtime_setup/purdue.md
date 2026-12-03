# 普渡校园查看与飞机地面启动

本页提供静态场景查看与飞机地面启动两个入口，均不提交 Agent 任务。当前状态与验证边界见[接入记录](../../plans/purdue.md)。

在仓库根目录首次下载并校验固定资源：

```bash
python3 simulation/scripts/prepare_purdue.py --fetch
```

已有归档时省略 `--fetch`，可离线校验和修复。资源和缓存位于 `artifacts/purdue/`；来源、哈希及许可状态见[资源清单](../../configs/purdue/resources.json)。

首次查看前，先按下方“飞机地面启动”的准备命令编译局部磁力计插件。用 Gazebo Harmonic 独立查看（命令会打开 GUI，但不启动飞机）：

```bash
GZ_PARTITION=afa_purdue_view \
GZ_SIM_RESOURCE_PATH="$PWD/artifacts/purdue/models" \
GZ_SIM_SYSTEM_PLUGIN_PATH="$PWD/artifacts/purdue/magnetometer" \
gz sim -r simulation/worlds/purdue.sdf
```

只检查 SDF 时使用 `SDF_PATH="$PWD/artifacts/purdue/models" gz sdf -k simulation/worlds/purdue.sdf`。`gz sdf` 的解析路径与运行时的 `GZ_SIM_RESOURCE_PATH` 不同。

退出使用终端 Ctrl-C。不要用 Baylands 任务启动脚本访问校园：该脚本仍启动 Baylands，地图位置校验也仍限定在原区域。校园地理参考及候选出生点已固定在资源清单，上述 GUI 命令只查看静态场景，不生成飞机。

## 飞机地面启动（航向、GPS 与相机已通过地面复核）

首次使用先准备磁力计修复；这会校验冻结版本并应用仓库内的 PX4 最小补丁，下载源码只在显式 `--fetch` 时发生：

```bash
python3 simulation/scripts/prepare_purdue_magnetometer.py --fetch --apply-px4
```

校园静态 GUI 同样需要已编译的局部插件。后续准备可省略两个选项；未知 PX4 版本、源码或资源哈希会被拒绝。回滚与修复来源统一见[修复范围](../../plans/purdue.md#航向修复实施范围用户已授权修复然后继续)。

先结束其他 PX4/XRCE 任务及当前 partition 的 Gazebo 实例。运行以下生产入口不会提交任务或解锁飞机：

```bash
simulation/scripts/start_simulation.sh --model x500_mono_cam --world purdue
```

等 PX4 终端出现 `Startup script returned successfully` 后，在相同 `GZ_PARTITION`、`ROS_DOMAIN_ID` 的另一终端运行：

```bash
camera/scripts/start_camera_bridge.sh --world purdue
```

不要提前启动相机桥；clock 话题可能干扰 PX4 世界发现。启动脚本先按资源清单的完整位姿创建飞机，再让 PX4 连接，避免冻结 PX4 自行生成飞机时忽略航向。校园使用 `artifacts/purdue/px4_rootfs` 独立保存参数和日志，不继承共享目录中的旧校准；源模型也保持原样，仅为校园生成单位匹配的模型副本。修复后实际结果见[地面复验](../../plans/purdue.md#航向修复结果2026-12-03)。当前只通过地面检查，任务入口和飞行航段尚未验收，不能使用 Baylands 地图入口提交校园任务。

## 校园人物场景

布局位置以[人物配置](../../configs/purdue/people.json)为准；模型及许可复用 [M6 人物资源](../../configs/m6/README.md#来源与许可)。不将此配置当作 Agent 已知的人物位置。

启动真实校园地面仿真时可选择 `empty`（默认无人）、`roof`（屋顶有人）、`ground`（仅地面有人）：

```bash
PURDUE_SCENE=roof simulation/scripts/start_simulation.sh --model x500_mono_cam --world purdue
```

切换在 PX4 启动前完成；配置失败时终止启动。已启动飞机实例后要换布局，先正常关闭本次仿真，再用新值重启，不在运行中的 PX4 旁切换。

若只打开本页的独立校园 GUI、尚未启动 PX4，可在同一 `GZ_PARTITION` 下直接切换：

```bash
/usr/bin/python3 simulation/scripts/configure_purdue_scene.py roof
/usr/bin/python3 simulation/scripts/configure_purdue_scene.py ground
/usr/bin/python3 simulation/scripts/configure_purdue_scene.py empty
```

脚本每次先移除自身旧人物并等待消失，再创建并核对实际位姿；存在 PX4、世界不可达或存在未知模型时拒绝，不清理其他实体。成功 JSON 仅面向操作者，不是检测结果。验证范围与当前 HOG 限制统一见[场景验收记录](../../plans/purdue.md#u01b-正式场景入口结果2026-12-03)。

## 校园地点查询

在工作区根目录加载 Jazzy 和 `communication/install/setup.bash` 后，显式选择[校园地点目录](../../map/config/README.md)：

```bash
ros2 run autonomous_flight_agent resolve_poi_server \
  --catalog "$PWD/map/config/purdue_places.json"
```

在同一 `ROS_DOMAIN_ID` 的另一终端查询：

```bash
ros2 service call /resolve_poi rosllm_srvs/srv/AtomicAction \
  '{input: "{\"query\":\"University Hall (UNIV)\"}", prev_output: ""}'
```

当前只收录该 OSM 原名，返回唯一候选的 WGS84 代表点；简称 `University Hall` 和中文译名尚未收录。其他名称返回当前目录未找到，不自动联网。此服务不启动飞机，也不把代表点转换成飞行目标。

默认不传 `--catalog` 时仍加载空目录；校园完整任务启动器尚未接入；实际查询结果可按下节只读查看，单独启动服务后不要再启动第二个同名服务。验证范围见 [U02a2b](../../plans/M7.md#u02a2b-校园真实目录接线2026-12-03)。

## 真实模型查询验收

在仓库根目录显式运行一次真实 API 验收；沿用 `.env` 原累计预算，失败后保留证据，勿批量重复运行。无需启动仿真或其他同名 ROS 服务。

```bash
set -a
source .env
set +a
mkdir -p artifacts/purdue/query_live_manual_01
ROS_DOMAIN_ID=97 FLIGHT_M7_LIVE_API=1 bash scripts/test_workspace.sh -q -o addopts= \
  tests/integration/agent_round/test_map_query_live.py \
  --basetemp="$PWD/artifacts/purdue/query_live_manual_01/test_temp_pytest"
```

每次人工复验改用新的证据目录，避免 pytest 清除旧材料。默认不设置 `FLIGHT_M7_LIVE_API` 时该用例跳过；显式 live 参数保留原账本，不用离线零消费账本代替。当前首次调用结果与待复验项见[真实模型结果](../../plans/purdue.md#首次真实模型查询结果2026-12-03基线-b39679c)。

## 查询结果的只读地图标记

在工作区根目录启动只读任务台，无需仿真或模型服务：

```bash
.venv/bin/python operator_ui/server.py --port 8765
```

浏览器打开 `http://127.0.0.1:8765`，在运行记录中选择已保存的校园查询。当前运行执行报告中的最后一个 resolve_poi 结果会自动显示：UNIQUE 为单个绿色地点，AMBIGUOUS 显示全部候选；未找到、错误、坏结果或切换到无查询的运行会清除旧标记。名称及 WGS84 坐标均取自实际工具返回，不从模型文本猜测。

查询展示为只读模式，标记不会转换为 goto 参数或填入任务；现有人工选点的 Baylands GPS/确认校验保持不变，不因此获得校园飞行入口。OSM 底图需要浏览器联网，候选来源可通过名称链接查看。实际验证与截图见[地图标记结果](../../plans/purdue.md#u02a3-查询结果地图标记结果2026-12-03)。

## 终端逐轮确认和查询结果回传

在已启动实际查询、观察、模型及执行器服务的终端会话中，输入查询目标。程序会展示本轮说明和全部动作参数，并提示“确认 <任务编号> / 拒绝 <任务编号>”。按提示完整输入；空行、单独“是”或上一轮的编号都不会放行动作。

确认后执行整组查询，真实报告自动交回模型；如果模型安排下一组动作，仍须确认新编号。拒绝就结束当前目标；FINISH 直接显示结束说明，不要求动作确认。默认同一目标最多请求模型 4 次，可用 ROS 参数 max_decisions 设置 1–4；它包含结束决策，实际模型请求照常计费。

当前主入口只允许 resolve_poi，其他工具整组拒绝；ask_for_information、网页动作确认和飞行续轮尚未接通。重启不恢复历史，新目标不带旧目标报告。操作规则见[控制契约](../../contracts/agent_decision.md)，实际验证范围见[U02b3 记录](../../plans/purdue.md#u02b3-终端确认与结果驱动规划结果)。已有地图页面仍用于读取保存的结果，不代表网页确认已完成。

付费查询专用用例已适配新回复和当前列表确认，使用 max_decisions=1，保留一次 API 调用上限；它只验证查询交付，不能当作真实模型自动结束验收。本批没有运行该用例，旧版单次查询证据仍按对应基线解释。
