# Baylands 地理地图任务

本入口装配 Baylands、模拟 GPS、真实地理地图和已有 Agent 服务。操作者填写任务，在地图选择并确认观察点，再发送可见任务文本。地图本身不直接派发飞行命令。

## 前置条件

使用[冻结环境](../../manifests/environment.yaml)，并已在仓库根目录运行 `bash scripts/build_workspace.sh`。真实模型调用使用项目现有 `.env` 配置；不在命令行、记录或页面粘贴密钥。先结束其他 PX4/XRCE 仿真。

首次获取 OpenRobotics 资源：

```bash
python3 simulation/scripts/prepare_baylands.py --fetch
```

已下载时可以不带 `--fetch` 离线校验。来源版本、归档 SHA256、许可和世界参考以 [resources.json](../../configs/baylands/resources.json) 为准；资源和 Fuel 缓存保存在 `artifacts/baylands/`，不提交大型模型。网络较慢时下载会保留 `.part` 文件，可重试续传；哈希不符会拒绝启动。

## 启动与操作

在项目根目录运行：

```bash
scripts/start_baylands_task.sh
```

浏览器打开 <http://127.0.0.1:8766>。记录目录由终端输出；需要指定时，在启动前设置 `BAYLANDS_RUN_DIR`，端口使用 `BAYLANDS_UI_PORT`。同一轮沿用同一 `ROS_DOMAIN_ID` 和 `GZ_PARTITION`；默认由入口设置，无须另外启动第二套服务。

1. 等待地图位置就绪。底图是 OpenStreetMap 的真实地理地图，需要浏览器联网；蓝点来自 PX4 全局位置估计，不是 Gazebo 真值。
2. 点击“连接真实入口”，等待其准备完成。填写任务，例如“起飞到 1.5 米，飞到我确认的观察点，拍照检测是否有人，交付结果，然后返航降落”。
3. 点击地图选择可达的观察点，填写名称及相对 Home 的高度，点击“确认标记并填入任务”。核对任务框中可见的经纬度、转换后的导航参数和高度。
4. 点击“发送并执行”。Agent 仍生成原有动作序列，飞行动作仍经过 Safety，结果出现在 Trace、照片和执行报告中。

改变地图标记须重新确认。位置过期、GPS 不在 Baylands、全局参考无效或确认后局部参考重置时，带确认令牌的提交会被拒绝。编辑任务文本会退出已确认状态，应重新选择并确认标记再发送。

终端 Ctrl-C 停止本入口创建的进程；退出进程不等于降落，先确认飞机已落地。浏览器当前没有网页急停接口。

## 本地地点查询最小单元

地图查询代码位于独立 `map/`，通过 `resolve_poi` 服务供 Agent 调用，不向 Agent 导入目录实现。接口与目录格式见[工具契约](../../contracts/tools_contract.md#resolve_poi)。当前默认目录为空，不含已核实建筑；查询应返回 `NOT_FOUND`，不能由模型猜测坐标。

首次使用先运行 `bash scripts/build_workspace.sh --packages-select autonomous_flight_agent --symlink-install`。正式任务入口已装配查询进程；也可在加载 Jazzy 及 `communication/install/setup.bash` 后单独验证（两个终端使用相同 `ROS_DOMAIN_ID`）：

```bash
ros2 run autonomous_flight_agent resolve_poi_server
```

```bash
ros2 service call /resolve_poi rosllm_srvs/srv/AtomicAction \
  '{input: "{\"query\":\"未配置的建筑\"}", prev_output: ""}'
```

单独调用查询不启动仿真或飞机。自定义目录使用 `--catalog <绝对路径>`，同目录须有对应 `.sha256` 文件；完整校验失败时入口非零退出，不发布服务。已有正式任务入口运行时勿另启同名地图服务。Agent 主链验证范围见 [M7 U02a2a](../../plans/M7.md#u02a2a-地图查询最小接线2026-12-02)。

## 推流插件与内存

Baylands 仿真入口自动调用 `build_gstreamer_plugin.sh`，校验冻结插件源码哈希后在 `artifacts/baylands/gstreamer_plugin/` 构建补丁副本，并优先加载该插件。使用已安装的 CMake、编译器及 Gazebo/GStreamer 开发库，不修改 PX4 源码或原插件；源码不匹配或构建失败时拒绝启动，不静默回退到有已知内存问题的原插件。构建来源及产物哈希见该目录的 `provenance.sha256`。

新插件优先使用 `nvcudah264enc/p4`；现代编码器无法创建时使用软件编码。运行中管线报错会记录 `GStreamer stopped` 并停止推流，ROS 相机桥仍独立工作。待处理图像队列保留至多两帧并丢弃旧帧，避免下游故障后无限积压；这不是整套仿真的内存总上限。地面实测和失败注入证据见 [推流修复记录](../../plans/baylands.md#推流修复实施范围)。

## 人物场景

启动后，在同一 ROS/Gazebo 环境中、飞机仍在地面时，可复用已有固定人物资源：

```bash
export ROS_DOMAIN_ID=89
export GZ_PARTITION=afa_baylands_task
simulation/scripts/configure_m6_scene.sh target --world baylands
```

本轮实测入口、地图截图、飞行及检测证据见 [task_08 验证记录](../../plans/baylands.md#完整任务复验-task_08)。已验证的是指定观察点及存在人物的画面；HOG 同时有背景误检，不能用返回框数直接报告人数。YOLO 和区域扫描尚未接入。

`empty` 可移除该人物。人物资源、固定姿态和许可仍以 [M6 场景定义](../../configs/m6/README.md) 为准；它是为仿真加入的目标，不代表真实地图上该处确有人员。场景真值不传给检测器。

## 能力边界

当前检测器是既有 OpenCV HOG 单图人物检测，不是 YOLO；地图确认提供的是已知观察点，不代表 Agent 已能自主解析任意地名或规划全区域覆盖搜索。地图标记转换使用 PX4 的实时局部参考和相同投影公式，高度沿用既有相对 Home 约定。

底图和模型可能来自不同时期，且地图渲染、网格地理配准和飞行位置估计各有误差；世界原点一致不能证明所有建筑边界精确对齐。首轮仅在已核对的近距离开放观察点测试，不把地图底图当作三维避障地图。

## 验证记录

各轮原始证据、失败和实测边界见 [Baylands 实施记录](../../plans/baylands.md)。不要把启动成功、组件测试或 HTTP 测试称为完整地图视觉任务完成。
