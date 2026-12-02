# 机器人系统目录重构

## 迁移前状态

2026-12-02 在 `refactor/robot-system-modules` 分支开始。核心代码位于 `src/flight_agent`，节点与部分业务混合在 `ros2_ws/src`；地图查询相关未提交修改随迁移保留，不覆盖或回退。原入口为 `ros_agent_srv.main()`，执行前安全检查由飞行动作服务内的 Gate 完成。

## 目标

按会话已确认方案，将 Agent、执行器、安全、飞行控制、相机、感知、地图、通信和 Trace 放在仓库同级。部件内部 `entrypoints` 保存 executable 的 main、对象/节点创建和退出；`adapters/ros2` 保存 Node 与 ROS 接线；`workflows` 保存流程；`components` 保存具体能力。没有实际用途的层不建空壳。

目录与职责的长期定义见 SPEC_DEV 第 3 章；本文件只记录迁移任务和证据。ROS 服务名称、字段、安全限制、授权、时效阈值、预算及失败策略不改变；不增加自主续轮。

## 约束

- 用户已授权本次目录及职责重构，实施分批进行；不提交、不推送。
- Node 与所属部件共存，不集中并入通信包。通信目录保留 `rosllm_srvs`、PX4 消息和版本转换。
- 不搬迁或复用旧 build/install；使用 `communication/build`、`communication/install`、`communication/log` 重新构建。
- Python 继续由根 pyproject 统一管理，以一个 `autonomous_flight_agent` ROS 安装包注册各部件 executable，源码仍各归所属部件。这样避免 Safety/vehicle 共享契约造成 ROS 包依赖循环。消息包和版本转换包名保留，Python 导入改为实际部件路径。
- 测试复用既有场景；只为抽离后的接口增加必要验证，不把替身链路声称为 SITL。

## 实施任务

1. 机械迁移与接线
   - 迁移核心模块、节点、UI、仿真、测评及测试；同步导入、资源路径、启动脚本与构建配置。
   - 复用原有测试验证迁移，不在本批改变流程和策略。
2. 按部件拆分
   - 先拆地图、观察和 LLM：入口持有 Node，能力实现留在部件。
   - 拆执行器：预校验、顺序执行与 ROS 服务适配分开。
   - 拆相机与检测：保留时钟、锁、缓存、子进程和失败处理语义。
   - 拆 Agent：提示/提取/交付、有人循环、ROS 客户端及 executable 装配。
   - 拆飞行装配：保留批准后才派发；PX4 后端和完成判定归 vehicle。
3. 文档与整体回归
   - 更新现行导航和运行说明；历史阶段记录保留当时路径。
   - 核对真实装配入口、未接入项与面试案例索引。

## 验证

迁移前运行既有非 SITL 测试建立基线。每批运行相关既有测试；最终执行核心/ROS/进程回归、干净 colcon 构建、Python 打包、脚本语法和入口检查。环境允许时运行受控 SITL；真实模型调用仅复用既有显式测试与预算，不自动运行付费参数组合。

现有测试覆盖安全拒绝与批准身份、状态读取失败零派发、序列预校验/前项输出/失败即停、相机时钟回退/时效/文件交付、检测故障及 Agent 进程调用。机械迁移本身不新增行为测试；拆分后重点检查入口仍创建真实对象、Node 实际调用抽离后的实现。

## 调用关系

主循环、ROS 服务边界与 Safety 派发顺序沿用 SPEC_DEV 第 4、5 章。目标部件关系为：

```text
agent.entrypoints --创建依赖、节点与会话--> agent.adapters / agent.workflows
agent.workflows --观察/模型/执行请求--> agent.adapters.ros2
behavior_executor.adapters --行为文本、动作调用接口--> behavior_executor.workflows
behavior_executor.workflows --动作参数及前项输出--> 各部件原子动作服务
vehicle.adapters --飞行动作提案--> safety.workflows.execution_gate
safety.workflows.execution_gate --获批命令--> vehicle.workflows.flight_execution
```

## 回滚

各批保留迁移映射；反向移动文件并恢复对应导入/入口注册即可回到批次前。禁止 `git reset --hard`，避免损失原工作区地图修改；原始文件快照保存在本地 `/tmp` 供精确核对。构建产物独立生成，不覆盖原工作区安装目录。

## 验证记录

- 基线启动发现虚拟环境 pytest 与 ROS `launch_testing` 自动插件接口不兼容；使用 `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` 运行既有测试，保留 ROS 库和真实节点行为，不替换生产对象。

## 安装入口变更

`ros2 run autonomous_flight_agent <executable>` 替代原分散的安装包入口；executable 名称、服务名、请求/响应字段和节点名保持不变。`scripts/build_workspace.sh` 使用显式 source paths，避免根 Python 包使 colcon 遗漏 communication 下的接口包。

本批发现 Jazzy colcon 的元数据读取使用 `literal_eval`，不能解析 pyproject 产生的 SpecifierSet repr；setup.py 在元数据读取结束后转为字符串，不移除 Python 版本约束。虚拟环境已离线重装本地 editable 分发包，避免旧元数据遮蔽新 executable。

## 过程证据

- 机械迁移后：核心、契约和 UI 测试 `251 passed`。
- 新接口工作区：px4_msgs、px4_msgs_old、rosllm_srvs 干净构建通过；统一 Python 包和 translation_node 构建通过。
- 初次并发基线运行在源码迁移后才结束：已通过 336 项，旧安装入口随后失败。这不构成迁移前已存在该故障的证据，最终以新入口完整回归为准。
- 新目录暴露 Trace 先导入 Safety 时的包初始化循环：移除 safety 根包的提前装配导出，改为从具体组件导入，并补充新解释器顺序回归。
- 测试使用系统冻结 OpenCV/NumPy；父进程先加载项目 typing_extensions，避免系统旧 typing_extensions 与项目 Pydantic 冲突。检测子进程沿用正式检测服务的系统图像环境，不升级模型或依赖。

## 当前实施结果

已完成会话确认的部件目录、Node 适配层、executable 入口、流程与具体能力拆分。入口创建节点和生命周期，Node 保留部件归属。原地图查询未提交内容随迁移保留；实现与验证完成时未提交或推送，后续提交按下方用户授权执行。

完整迁移清单：[旧文件到新文件映射](robot-system-file-map.json)。该清单记录机械迁移目标；同一文件后续抽出的流程和组件以实际代码及 SPEC_DEV 职责为准。

### 最终验证

| 检查 | 命令或入口 | 结果与边界 |
|---|---|---|
| 默认回归 | `bash scripts/test_workspace.sh -q tests --maxfail=1` | 506 passed，2 skipped，14 deselected；不调用真实付费模型 |
| 安装五进程 | `TEST_TEMP_CLEAN_INSTALL="$PWD/communication/install" ROS_DOMAIN_ID=94 bash scripts/test_workspace.sh -q "$PWD/tests/integration/agent_round/test_process_round.py" -o pythonpath=` | 1 passed；在 /tmp 运行，确认 Python 模块和 executable 来自安装目录；固定模型和外部 PX4 替身 |
| 飞行 SITL | `ROS_DOMAIN_ID=0 bash scripts/test_workspace.sh -q -s -m sitl -k 7f-takeoff-land tests/sitl/vehicle/test_flight_sitl.py` | 1 passed，4 deselected；真实服务、Gate、后端、PX4/Gazebo 起飞 3 米及降落 |
| 相机 SITL | `ROS_DOMAIN_ID=0 bash scripts/test_workspace.sh -q -s -m sitl tests/sitl/vehicle/test_capture_photo_sitl.py` | 1 passed；正式入口两次拍照、来源/文件核对、暂停后拒绝旧缓存 |
| 代码检查 | Ruff、配置内 mypy、`git diff --check` | 通过；mypy 检查 66 个核心文件，ROS 接线由运行测试验证 |
| 数据与环境 | 三个 validation 脚本 | 30 个开发用例、3 个 split manifest、环境声明通过；Validation/Frozen Test 仍为草稿 |
| 安装与锁 | `scripts/build_workspace.sh`、`uv lock --check --offline` | 5 个包构建通过，锁文件检查通过；本地 editable 包离线重装成功 |

证据：`artifacts/refactor/validation-summary.json`、`artifacts/refactor/source_sha256.json`、`artifacts/refactor/installed-processes/`；飞行证据 `artifacts/m4-7f/pytest-20261202T094736058595Z/`，地面相机证据 `artifacts/m6_t03b/20261202T094930Z/`。

### 改动规模

机械迁移清单包含 443 个文件。未暂存的新目录不会出现在普通 `git diff --stat` 中；实现完成、暂存前的索引视图为 503 files changed, 328 insertions(+), 26901 deletions(-)，包含旧路径删除和用户原有改动，不能解读为业务代码净删除。新增目录及拆分文件见迁移清单与工作区状态。

### 验证限制

本轮没有重跑真实付费模型任务、完整浏览器人工操作或全部 GoTo/RTL SITL 参数组合；不宣称系统 benchmark 或真机通过。已有相关离线与替身回归保留。目录迁移不增加自动续轮或运行中安全监测能力。

面试笔记更新 Q05 的环境混用证据，并新增 Q16 的包初始化循环与新解释器回归案例。

## 提交授权

用户在实现验收后明确要求提交并推送当前重构分支。按 AGENT.md 将字节内容不变的迁移与职责拆分分开提交：`v0.10.115` 保存 352 个纯移动，`v0.10.116` 保存其余模块拆分、接线、测试与文档（含迁移保留的地图查询改动）。本次只推送 `refactor/robot-system-modules`，不合并 main。
