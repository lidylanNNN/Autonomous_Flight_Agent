# 三框实时演示

## 目标

任务台同时显示地图、Gazebo 窗口和机载相机，右侧保留任务交互。沿用已有地图与任务链；显示数据不进入 Agent，不新增飞行控制。用户于 2026-12-04 要求在内存保护后实施。

## 实施前状态

地图已有独立 iframe；Gazebo 历史录像与拍照结果共用 viewer。现有 ROS 相机输出 `/camera/image_raw`，任务台尚无连续图像读取。内存保护见[运行说明](../docs/runtime_setup/memory_protection.md)。

## 约束

所有本次演示进程进入已有内存限制组。显示端只保留最新帧，最长边 960 像素、上限 5 帧/秒；无新帧超过 2 秒后隐藏旧图并提示断流。采集明确指定的 Gazebo X11 窗口，不采集整个桌面。历史资料与当前画面独立标注，不声称时间同步。

## 实施步骤

1. 分离三个框，历史录像与交付照片保留独立展示，验证既有网页交互。
2. 在 operator_ui 内接入只读显示采集与 HTTP 快照：采集进程持有一个 ROS 图像订阅、一个窗口编码进程；HTTP 服务读取两路最新快照；页面独立轮询，不调用拍照工具。限幅、丢弃旧帧，历史记录不冒充实时。
3. 在内存限制组启动校园地面仿真和相机桥，指定 Gazebo 窗口，在浏览器核对新帧、断流和资源用量；不解锁、不请求模型、不提交飞行动作。

## 数据流

相机桥 --sensor_msgs/Image--> 显示采集进程

Gazebo 指定窗口 --X11 窗口像素--> 显示采集进程

显示采集进程 --两路最新 JPEG 与接收时间--> 快照目录

HTTP 服务 --最新画面与时效状态--> 浏览器三个显示框

## 验证

复用已有网页交互回归；补充正式 HTTP 路由的缺流、旧帧及合法来源检查。真实校园画面核对独立于替身消息测试，失败和内存超限如实记录。

## 回滚

撤回新增显示采集、HTTP 快照入口和三框布局；恢复原 viewer。地图、Agent、拍照及 Safety 接口保持原定义。内存保护独立保留。

## 实施结果（2026-12-04）

三个显示框已接入正式任务台。`scripts/start_purdue_views.sh` 装配真实校园仿真、Gazebo GUI、相机桥、`operator_ui/live_frames.py` 和 HTTP 服务。GUI 窗口由本次进程组及窗口标题共同确定，拒绝根窗口和非 Gazebo 标题；只读相机订阅保留最新一帧。显示采集与独立专用浏览器都在内存限制组内运行。

已有历史媒体保留在独立折叠区。地图沿用实际地点查询记录；本批没有接入校园飞机实时位置，也没有接入新 Agent 会话。实际画面与选中的历史任务记录未做时间同步，页面明确标注。

### 验证结果

- `pytest -q tests/operator_ui`：19 passed；HTTP 真实监听需要在沙箱外运行。首次受限运行因不允许创建 socket 失败，没有修改代码绕过测试。
- Ruff、JavaScript 语法、六个启动脚本的 Bash 语法及 diff 检查通过。
- 真实校园仿真、ROS 相机桥、指定 Gazebo 窗口、正式采集及 HTTP 入口，在 Chrome 中三框同时可见。首次验证见[截图](../artifacts/purdue/views_live_01/three_views.png)和[连续帧检查](../artifacts/purdue/views_live_01/test_temp_browser_result.json)。
- 最终入口重启后，窗口所属 PID 属于本轮 GUI 进程组。暂停显示采集，两路过期图都隐藏；恢复后自动显示。独立暂停窗口编码时，相机仍可见，验证两路互不冒充。见[最终截图](../artifacts/purdue/views_live_02/three_views.png)和[断流结果](../artifacts/purdue/views_live_02/test_temp_stream_check.json)。没有暂停仿真或飞控。
- 真实 PX4 只读采样取得 10 条未解锁状态和 5 条落地状态；RGB 通道及带行填充图像的编码检查通过。首次检查误用无版本后缀的状态话题而未取到数据，核对冻结采集器后改用 vehicle_status_v1；失败说明保留。见[地面与编码结果](../artifacts/purdue/views_live_02/test_temp_ground_result.json)。
- 全部显示和仿真进程的内存峰值约 1.55 GiB，小于现有 3 GiB 上限；峰值是该用户 slice 自启用以来的累计峰值，不是性能上限保证。见[资源记录](../artifacts/purdue/views_live_02/test_temp_memory.txt)。

### 改动文件

显示实现：`operator_ui/index.html`、`style.css`、`app.js`、`server.py`、新增 `live_frames.py`；装配入口：新增 `scripts/start_purdue_views.sh`；验证：新增 `tests/operator_ui/test_live_frames.py`；文档：本计划、校园运行手册及面试 Q13 后续。内存保护单独提交为 v0.10.130；本批显示改动对应 v0.10.131。
