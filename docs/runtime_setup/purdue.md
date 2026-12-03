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

退出使用终端 Ctrl-C。不要用 Baylands 任务启动脚本访问校园：该脚本仍启动 Baylands，地图位置校验也仍限定在原区域。校园地理参考、飞机出生点及飞行任务装配尚未接入。
