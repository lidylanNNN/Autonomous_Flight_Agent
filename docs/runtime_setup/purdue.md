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

内存保护由启动脚本自动启用；额度、独立 GUI 命令的保护方式和停止方法见[内存保护](memory_protection.md)。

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

默认不传 `--catalog` 时仍加载空目录；校园有人任务入口见[校园任务启动](#校园有人任务入口)；完整楼顶任务尚未验收；实际查询结果可按下节只读查看，单独启动服务后不要再启动第二个同名服务。验证范围见 [U02a2b](../../plans/M7.md#u02a2b-校园真实目录接线2026-12-03)。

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

当前主入口已开放共享 Registry 的既有八个工具，未知工具整组拒绝；模型提问使用 WAIT_USER，网页动作确认已接通。工具开放与确认接线已验证，校园任务入口现已装配，使用下方专用启动脚本；只读三框入口仍不接收任务。重启不恢复历史，新目标不带旧目标报告。操作规则见[控制契约](../../contracts/agent_decision.md)，实际验证范围见[U02b3 记录](../../plans/purdue.md#u02b3-终端确认与结果驱动规划结果)。地图查询标记用于读取结果，整轮动作确认使用交互区的独立按钮。

付费查询专用用例已适配新回复和当前列表确认，使用 max_decisions=1，保留一次 API 调用上限；它只验证查询交付，不能当作真实模型自动结束验收。本批没有运行该用例，旧版单次查询证据仍按对应基线解释。

## 独立安装入口的启动前检查

提交代码后先重建安装副本，再运行独立入口；仓库目录下 import 到源码不能证明安装副本已更新：

```bash
bash scripts/build_workspace.sh --packages-select autonomous_flight_agent
source /opt/ros/jazzy/setup.bash
source communication/install/setup.bash
export PYTHONPATH="${PYTHONPATH:-}:$PWD/.venv/lib/python3.12/site-packages"
```

从独立脚本核对实际安装路径及模块字节，避免 stdin Python 在仓库目录优先读到源码。无 API 的实际入口确认预检及失败原因见[安装修复记录](../../plans/purdue.md#真实模型验收中断与安装修复)。本次成功的两轮真实模型记录见[验收结果](../../plans/purdue.md#u02b3-真实模型查询与结束验收结果)；旧的单请求付费用例仍只证明查询交付。

Coding Agent 正常测试已获用户授权，可代为输入当前列表确认；来源和负例规则见[测试代确认](../../contracts/agent_decision.md#测试时由-coding-agent-代确认)，测试记录须如实区分代确认和用户现场确认。

## 模型提问后回答

模型发现缺信息时，终端直接显示它生成的问题，并提示“回答 <问题编号> <内容> / 取消 <问题编号>”。按提示填写当前编号和非空回答，程序会把原目标、历史问答和已有执行结果交回模型；新动作列表仍要本轮确认。空行、旧编号、只有编号没有内容都不会恢复，取消结束当前目标。

等待期间没有工具或模型调用；同一目标最多四次模型决策的上限包含提问轮，不因回答重置。重启或开始新目标不保留问答，本批不提供终端等待计时超时或空中等待安全保证。模型自己生成问题的真实验收及测试输入来源见[U02c 结果](../../plans/purdue.md#u02c-自主提问与回答恢复结果)。

## 网页回答问题与确认本轮动作

已有观察、LLM、执行器和地点查询服务就绪后，在项目根目录启动现有任务台：

```bash
bash scripts/start_operator_ui.sh --live-dir artifacts/operator_ui/my_query_session
```

打开任务台后点击“连接真实入口”，在实时会话中提交目标。模型需要补充信息时，网页显示其原问题；在输入框填写回答并点击“发送回答”，或点击“取消当前目标”。模型给出动作后，页面展示整组名称和完整参数，使用“确认执行这一组”或“拒绝本轮”。不需要手工拼问题编号或终端命令。

刷新会恢复当前待回答问题或待确认列表；历史回放只读。旧页面、重复点击及已经提交的回答或确认会被拒绝，应等待界面更新，不能靠重复发送恢复。原目标、问答和执行记录分别保留，新的待执行列表不使用上一轮成功报告。

早期网页验收只覆盖地点查询；当前工具范围见控制契约，校园任务启动方式见下文。真实浏览器的查询、取消、拒绝及模型替身范围见[网页验收记录](../../plans/purdue.md#u02c3-网页交互结果)。本测试中的目标、回答和确认由浏览器自动化按用户授权提供，不冒充人工现场操作。

## 规划前读取相机参数

已有 capture_photo_server 与相机桥接正常运行时，会同时提供只读 get_camera_observation。Agent 在每次规划前读取当前有效 CameraInfo 并放入实际 prompt；无需先拍照。读取失败或没有当前有效帧时明确显示 unavailable，不使用历史文件或默认参数。机体到相机安装外参及光学坐标约定仍未核实，不能据此承诺楼顶覆盖。参数定义见[服务契约](../../contracts/rosllm_services.md#get_camera_observation读取当前相机参数)。

## 地图、Gazebo 和相机三框演示

启动入口：`bash scripts/start_purdue_views.sh`。该入口自动进入[内存保护组](memory_protection.md)，启动真实校园地面仿真、Gazebo GUI、相机桥、显示采集和只读 UI；不启动 Agent、模型或飞行动作服务。默认地址为 `http://127.0.0.1:8767`，运行目录输出到终端。

Gazebo 画面只采集指定的 `Gazebo Sim` 窗口，机载相机读取 `/camera/image_raw`；两路最长边 960 像素、上限 5 帧/秒，各覆盖同一张快照。超过 2 秒没有新帧就隐藏旧图。页面的实时画面独立于当前选择的任务记录，历史录像和照片在折叠区，不保证三路时间同步。地图仍复用既有地点查询记录，选择校园查询记录查看建筑位置；此入口未接入校园飞机实时地图，也不开放地图派发。

显示采集需要 X11 的 `DISPLAY`、`xwininfo`、`xprop`、已有 `ffmpeg` 和系统 OpenCV/ROS Python 环境。可以分别运行 `operator_ui/live_frames.py --output-dir <目录> --gazebo-window-id <窗口ID>` 与 `operator_ui/server.py --frames-dir <同一目录>`；独立命令应通过内存保护脚本启动。专用浏览器也必须进入保护组并使用独立用户目录，禁止复用组外已有浏览器进程。

Purdue 启动脚本会在 Gazebo 窗口出现后请求跟随当前机型，响应保存在运行目录的 `gazebo_follow.log`。浏览器顶部并排显示两路实时画面，地图位于任务记录下方。

### 云台机型只读观察

```bash
PURDUE_VIEWS_MODEL=x500_gimbal bash scripts/start_purdue_views.sh
```

此入口通过同一相机桥显示 1280×720 的云台相机画面。恢复固定前视相机时，去掉 `PURDUE_VIEWS_MODEL`。任务入口目前仍使用固定相机，云台机型的验证范围见[云台接入结果](../../plans/inspect_target.md#云台机型接入结果2026-12-09)。

## 校园有人任务入口

在仓库根目录运行：

```bash
bash scripts/build_workspace.sh --packages-select autonomous_flight_agent
bash scripts/start_purdue_task.sh
```

先正常结束其他 PX4/XRCE 和本项目旧环境，避免启动第二套实例。入口复用只读三框启动器，显式启用任务模式；默认 UI 地址 `http://127.0.0.1:8767`。可用 `PURDUE_TASK_RUN_DIR` 和 `PURDUE_TASK_UI_PORT` 指定记录目录及端口。内存限制保持不变。

启动读取已有 `.env` 配置和累计预算账本；账本缺失、未结算、余额不足或六个 Agent 安装文件与源码不一致时拒绝继续，不初始化或清零消费。模型密钥只传给 LLM 服务。真实地面观察、相机参数及所有动作服务通过只读预检后才提供 UI；启动本身不调用模型或动作。`ready.json` 记录预检证据。

点击“连接真实入口”后提交目标，模型给出列表时逐组确认或拒绝。原始任务、模型回复、执行报告、相机及世界状态保存在同一运行目录；任务记录重开后仍可回放。地图默认居中普渡校园，但飞机实时地图和原 Baylands 点选派发没有扩展至校园，不能把地图标记当作自动生成的飞行目标。

实际验收用“起飞到 3 米、原地拍一张新照片、返航降落”作为明确测试输入，真实模型返回 takeoff/capture_photo/rtl，随后由测试驱动拒绝，零物理动作。它验证真实服务与模型规划入口，不证明楼顶任务成功；记录见 [U03b1b 结果](../../plans/M7.md#u03b1b-校园入口验收结果)。

## 首次楼顶试跑的已知缺口

当前入口不自动收紧 PX4 的 MPC_XY_VEL_MAX。实测默认 12 m/s 高于现有 Safety JSON 的 8 m/s，会拒绝起飞。首次飞行仅临时使用 3 m/s，落地后已恢复；不要把这次设置当成启动脚本已完成的能力，也不要放宽 Safety 以通过测试。

首次楼顶任务实际起飞至 10 米，但没有到建筑观察位置或拍照；多轮后较早查询结果从模型输入中消失；现已修复单目标历史组装并通过接线回归，真实楼顶任务尚未复验。模型尚未生成正确的地点导航参数。本次由测试侧独立 RTL 结束，结果与根因证据见[U03b1 未通过记录](../../plans/M7.md#u03b1-首次真实楼顶任务试跑未通过)。

## 单目标上下文

单目标内模型原文、用户补充、动作确认和实际报告累计传递；等待回答或执行下一任务不清空较早查询。只有 LLM FINISH 记为模型正常结束，其他退出是中止；独立任务成功仍看实测证据。新目标与重启不恢复前一个目标历史。字段和运行上限以[控制契约](../../contracts/agent_decision.md#单目标上下文与结束边界)为准。

完整离线回归与 Gazebo 仿真请串行运行：先正常结束已落地的仿真再运行完整回归，维持现有内存上限，不为并跑提高限额。本次只恢复只读证据页，未重启仿真或提交飞行动作。
