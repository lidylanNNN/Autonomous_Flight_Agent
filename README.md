# Autonomous Flight Agent

**飞行自主机器人**

用自然语言给仿真无人机下达任务，并在网页上查看模型提出的动作、确认执行和核对结果。项目基于 ROS 2 Jazzy、PX4 SITL 和 Gazebo Harmonic，参考 [ROS-LLM 的任务循环](https://github.com/huawei-noah/HEBO/tree/1573874e81e97213761a67950130e006bf13cf6d/ROSLLM)。

模型负责理解目标、选工具和填参数。操作员确认整组动作，Safety Gate 根据当前飞行状态和限制逐项检查，PX4 负责实际飞控。项目当前在受控仿真中验证这条流程。

## 演示

[![Purdue 任务台录屏预览，左侧为 Gazebo 和机载相机，右侧为任务交互](docs/demo/purdue-flight-ui.jpg)](docs/demo/purdue-flight-ui.mp4)

[打开或下载演示视频（1 分 31 秒，MP4）](docs/demo/purdue-flight-ui.mp4)

输入任务：

> 飞到普渡大学校园的 University Hall，拍一张楼顶照片，然后返回起点降落。

录屏展示了从网页提交任务、查询地点和确认动作，到起飞、导航、拍照、返航的过程。任务未指定高度，模型提出 30 米，测试操作员核对参数后按组确认。左侧显示 Gazebo 跟随镜头和机载相机，右侧显示指令、计划及执行结果。PX4 最终状态确认已落地并上锁。照片的楼顶覆盖范围仍待独立验证。[M7 任务与证据](plans/M7.md)

## 如何工作

1. Agent 获取当前观察，再读取操作员的目标。模型通过工具简介选择候选，可用 `describe_tools` 批量读取具体参数、调用规则和返回说明。
2. 模型可以请操作员补充信息，也可以提出完整动作列表。操作员确认后，执行器才按顺序派发，任一步失败时停止剩余动作。
3. 飞行动作经 Safety Gate 检查，由飞行动作服务结合 PX4 状态判断是否完成。Agent 用工具结果和新观察决定是否继续、提问或结束，并保留运行记录供回放。

[总体设计](SPEC_DEV.md) · [规划与确认协议](contracts/agent_decision.md) · [工具接口](contracts/tools_contract.md)

## 本地运行

使用已配置的 Ubuntu 24.04、ROS 2 Jazzy、PX4 SITL 和 Gazebo Harmonic 环境。安装与版本见[环境手册](docs/runtime_setup/px4_ros2_gazebo.md)和[版本清单](manifests/environment.yaml)。真实模型任务还需要按[校园运行手册](docs/runtime_setup/purdue.md#校园有人任务入口)配置模型和预算账本。

在仓库根目录运行：

```bash
bash scripts/build_workspace.sh
bash scripts/start_purdue_task.sh
```

打开 [本地任务台](http://127.0.0.1:8767)，点击「连接真实入口」，输入目标并按提示回答或确认。只想看地图、Gazebo 和相机时，可运行 `bash scripts/start_purdue_views.sh`。[内存限制与停止方法](docs/runtime_setup/memory_protection.md)

运行开发回归：

```bash
bash scripts/test_workspace.sh -q tests
```

常规回归与 SITL 验收的范围见[测试与测评说明](SPEC_DEV.md#8-测试测评与证据)。

## 代码与进度

| 路径 | 职责 |
|---|---|
| `agent/`、`behavior_executor/` | 模型规划、任务交互、动作校验与顺序执行 |
| `safety/`、`vehicle/` | 飞行检查、状态观察、PX4 适配和完成判定 |
| `map/`、`camera/`、`perception/` | 地名查询、取图和人物检测 |
| `operator_ui/`、`tracing/` | 网页操作、运行记录和回放 |
| `simulation/`、`communication/`、`evaluation/` | 仿真装配、ROS 接口和测评资产 |

当前阶段是 [M7 有用任务](plans/M7.md)。上面的视频证明了指定场景下的查址、导航、拍照和返航链路，楼顶人员检查与完整任务验收仍有待验证。[M8](plans/M8.md) 将评估同类任务的完成率、失败原因和成本，目前没有冻结测评成绩。开发与协作规则见 [AGENT.md](AGENT.md)。
