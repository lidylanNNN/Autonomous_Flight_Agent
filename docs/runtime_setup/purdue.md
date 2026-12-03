# 普渡校园独立场景查看

此入口只准备并加载校园静态场景。当前状态与验证边界见[接入记录](../../plans/purdue.md)，不用于启动飞机或提交 Agent 任务。

在仓库根目录首次下载并校验固定资源：

```bash
python3 simulation/scripts/prepare_purdue.py --fetch
```

已有归档时省略 `--fetch`，可离线校验和修复。资源和缓存位于 `artifacts/purdue/`；来源、哈希及许可状态见[资源清单](../../configs/purdue/resources.json)。

用 Gazebo Harmonic 独立查看（命令会打开 GUI）：

```bash
GZ_PARTITION=afa_purdue_view \
GZ_SIM_RESOURCE_PATH="$PWD/artifacts/purdue/models" \
gz sim -r simulation/worlds/purdue.sdf
```

只检查 SDF 时使用 `SDF_PATH="$PWD/artifacts/purdue/models" gz sdf -k simulation/worlds/purdue.sdf`。`gz sdf` 的解析路径与运行时的 `GZ_SIM_RESOURCE_PATH` 不同。

退出使用终端 Ctrl-C。不要用 Baylands 任务启动脚本访问校园：该脚本仍启动 Baylands，地图位置校验也仍限定在原区域。校园地理参考及候选出生点已固定在资源清单，上述 GUI 命令只查看静态场景，不生成飞机。

## 飞机地面启动（接线已实现，实测待完成）

先结束其他 PX4/XRCE 任务及当前 partition 的 Gazebo 实例。运行以下生产入口不会提交任务或解锁飞机：

```bash
simulation/scripts/start_simulation.sh --model x500_mono_cam --world purdue
```

等 PX4 终端出现 `Startup script returned successfully` 后，在相同 `GZ_PARTITION`、`ROS_DOMAIN_ID` 的另一终端运行：

```bash
camera/scripts/start_camera_bridge.sh --world purdue
```

不要提前启动相机桥；clock 话题可能干扰 PX4 世界发现。启动脚本先按资源清单的完整位姿创建飞机，再让 PX4 连接，避免冻结 PX4 自行生成飞机时忽略航向。当前首次实测被旧 XRCE 实例保护拒绝，GPS、落地未解锁状态与图片尚未验收，不能发起飞行或使用 Baylands 地图入口提交校园任务。
