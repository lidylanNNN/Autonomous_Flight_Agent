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
