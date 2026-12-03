# Baylands 地图与 GPS 联动

## 目标

用户指令引用地图上的地理标记，经确认后飞往对应仿真地点，执行视觉检查并交付证据。地图使用 WGS84 地理位置，不能用自绘坐标冒充地理地图。

## 接入前基线

接入前已有 PX4 v1.16.2、Gazebo Harmonic、拍照及单图人物检测链。Baylands 世界文件已随冻结 PX4 安装，但模型未缓存；相机桥固定为 default 世界。当时尚无 Baylands 实测或地图标记确认入口。

## 约束

复用既有 Agent、Safety 和飞行动作；不直接从地图向 PX4 派发命令。未检出仅说明已观察画面，不能声称全区域无人。外部场景几何与地理位置只用于导航、场景布局及评测，不把人员真值输入检测器。

## 实施批次

1. 接入 Baylands 资源准备、正式启动入口及相机桥。沿用官方世界地理参考；模型缓存放在 artifacts，锁定资源版本与下载哈希。回退选择 default 或 m7-warehouse，不修改冻结 PX4 源文件。
2. 接入地理标记选择和确认，将确认的位置转换到现有 goto 使用的局部参考；地图展示 PX4 实测位置，不用世界真值冒充估计位置。
3. 在已验证观察点配置人物或无目标场景，通过原 Agent 入口完成飞行、拍照、检测及返航；YOLO 替换与全区域扫描另按实际需要实施，不把现有 HOG 称为 YOLO。

## 验证

第一批检查脚本参数、资源缺失拒绝和默认桥接回归；真实地面启动检查 park 实体、模拟 GPS 与世界原点、实际相机帧和落地未解锁状态。后续批次检查地图地标与场景控制点的对齐误差，再验证经确认位置的真实飞行与视觉产物。组件检查不代替 SITL 证据。

## 地理配准边界

地理参考存在不代表场景网格与当前地图影像精确对齐；地图中的标记须通过控制点核对后才用于飞行。Baylands 是否适合楼顶搜索取决于实际相机画面和可用观察点。

## U01a1 地名与场景建筑核对（2026-12-02）

### 结论

本轮只读核对完成，U01a1 验收未通过：尚未确认一个可按地名查询、且对应冻结 Baylands 同一栋建筑的目标。没有改写正式地点目录、服务、世界文件或飞行配置；U01a2 尚不具备已确认的建筑输入。

### 来源与变换

基线为 `8348823`，沿用 `configs/baylands/resources.json` 冻结的 Baylands v3 及世界哈希。世界地理参考为纬度 `37.412173071650805`、经度 `-121.998878727967`；park 的世界位姿平移为东 205 米、北 155 米。

本地三个 DAE 以材质组织几何，没有可直接关联 OSM 标识或建筑名称的独立实体。核对使用 DAE 节点矩阵、单位数值 `meter=1`、Z_UP 和世界水平平移，不按单位名称 `centimeter` 再缩放；没有为贴合地图拟合平移、旋转或比例。此处只验收水平几何，不给出楼高或飞行高度结论。

原始地图来自 [OSM 官方地图 API](https://www.openstreetmap.org/api/0.6/map?bbox=-122.006,37.406,-121.991,37.419)，本地下载文件时间为 `2026-12-02T11:44:00.874237Z`。范围为西 -122.006、南 37.406、东 -121.991、北 37.419；来源和许可为 OpenStreetMap contributors / ODbL，使用时须按 [OSM 许可说明](https://www.openstreetmap.org/copyright)署名。

使用实际 `operator_ui.map_target.project()` 将 WGS84 投影到世界参考，不把像素或场景真值冒充 GPS。原始文件、脚本、图片的 SHA256 及下载 URL 保存在本轮 manifest，DAE 哈希另见 mesh summary。

### 候选与对齐结果

| OSM 对象 | 来源事实 | 本轮判定 |
|---|---|---|
| way 34516051，v2 | 仅有 `building=roof`，没有 name；闭合轮廓去除重复末点后的顶点均值为纬度 37.413931992857144、经度 -121.9993405142857 | 与模型西北弧形金属顶棚形状相近，尚不能确认为具名建筑 |
| way 319355836，v2 | `amenity=toilets`、`building=yes`，没有 name | 已取得真实轮廓，尚未确认对应模型建筑 |
| way 1529213670，v2 / way 1529213671，v1 | 名称 Heart Barn / Hay Barn，标签 check_date 为 2026-06-13 | 已取得具名建筑来源，尚未确认冻结模型中存在对应实体；不能由新旧时间差直接断言缺失 |

对 way 34516051 的轮廓和对应区域 `Metal_Roof` 三角面，使用 0.1 米网格中心采样比较水平投影。OSM 面积中心为东 -42.0302、北 196.4758 米，模型投影面积中心为东 -45.8861、北 198.1247 米；模型减地图为东 -3.8559、北 1.6489 米，距离约 **4.1937 米**。投影交并比约 **0.3247**。

这是两份轮廓的离线比较，受屋顶分段、轮廓定义及源数据精度影响；不是测绘真值误差，也不是可用于全园区的校正量。名称、建筑用途及同一实体身份尚未确认，不能以轮廓相似替代任务验收。

### 验证与证据

本轮实际执行原始 OSM XML 解析、冻结 DAE 顶点和三角面提取、生产投影函数调用及叠加绘图；已查看全局叠加图和候选细图。没有启动 ROS、Gazebo、模型推理或飞行动作，不能称为 SITL 或屋顶可见性验证。

证据目录为 `artifacts/m7_u01a1/20261202114141Z/`：

- [原始 OSM](../artifacts/m7_u01a1/20261202114141Z/test_temp_osm_map_www.osm)、[源文件清单](../artifacts/m7_u01a1/20261202114141Z/test_temp_manifest.json)、[冻结几何摘要](../artifacts/m7_u01a1/20261202114141Z/test_temp_mesh_summary.json)。
- [整体叠加图](../artifacts/m7_u01a1/20261202114141Z/test_temp_overlay.png)、[候选细图](../artifacts/m7_u01a1/20261202114141Z/test_temp_candidate.png)、[比较结果](../artifacts/m7_u01a1/20261202114141Z/test_temp_comparison.json)。
- 同目录的 `test_temp_mesh.py`、`test_temp_roofs.py`、`test_temp_overlay.py`、`test_temp_compare.py` 保留提取和比较方法；使用系统 Python 的 NumPy、SciPy、Matplotlib，不新增项目依赖。

主域 API 请求超时后，使用官方 www 域成功取得数据。Sunnyvale 官方园区地图 PDF 的直接下载返回 HTTP 403，本轮未读取该 PDF，不以其搜索摘要确认建筑身份。

### 剩余工作

下一最小批次应在不飞行的条件下，对候选位置取得模型局部俯视及侧视，核对实际屋顶、墙体和周边道路；同时补齐名称或可追溯人工别名的依据。确认同一建筑后才能写正式目录并推进 U01a2。若只能确认开放顶棚，须先评审是否符合原屋顶检查任务，不能默认用顶棚替换建筑。

没有独立计量有效工时，不据自然耗时调整排期。本轮只增加核对记录，撤回时删除该记录即可，不涉及运行回滚。

### 局部几何复核（2026-12-02，基线 64388ae）

已继续完成上述候选局部俯视及斜侧视。复用三个冻结 DAE 和原水平变换，提取与候选窗口相交的三角面，按材质类别着色；为查看设施，省略 `Branch-lib`、`Object001-lib`、`Leaves-lib`、`Bark-lib`。这些离线图不含纹理、实际相机投影和植被遮挡，不能判定相机可见范围。

| 窗口（世界东、北中心；半宽） | 已检查的局部结果 |
|---|---|
| 弧形候选（-43、197 米；24 米） | 存在分段金属顶棚、支撑立柱和周边野餐桌，视图中未见围合墙体；可确认该模型候选是开放顶棚，不能直接按原楼顶检查任务交付 |
| 厕所候选（173、35 米；25 米） | 提取到地形、步道、沙地、混凝土和野餐桌，未在保留的非植被网格中找到对应厕所墙体、屋面 |
| Heart Barn / Hay Barn 区域（-153、140 米；36 米） | 提取到地形、停车场及路缘，未在保留的非植被网格中找到对应谷仓墙体、屋面 |

窗口结果不代表整个 Baylands 没有建筑，也不排除材料归类、源模型简化或其他位置存在候选。网格绝对竖直位姿未复核，不将图中 z 值写成楼高。边界相交三角面保留完整顶点，斜视图可能延伸出窗口，不将这些边界显示特征解释为新设施。

证据在 `artifacts/m7_u01a1/local_views/`：[顶棚俯视和斜侧视](../artifacts/m7_u01a1/local_views/test_temp_roof.png)、[厕所区域](../artifacts/m7_u01a1/local_views/test_temp_toilets.png)、[谷仓区域](../artifacts/m7_u01a1/local_views/test_temp_farm.png)、[各材料三角面统计](../artifacts/m7_u01a1/local_views/test_temp_summary.json)、[哈希及范围](../artifacts/m7_u01a1/local_views/test_temp_manifest.json)。

执行命令为 `MPLCONFIGDIR=/tmp/m7-mpl /usr/bin/python3 artifacts/m7_u01a1/local_views/test_temp_views.py`，最终退出码 0，三张图已逐一查看。首次提取遇到空三角面索引而失败，跳过空 primitive 后重跑，保留失败说明；首次斜视按材质分组排序遮住设施，改为统一三角面排序后重新检查。没有改生产代码或依赖，也没有启动 ROS、Gazebo、相机或飞行。

本批的局部几何核对已完成，U01a1 仍未通过。继续推进前需确定原任务所用的可验证建筑：可另选冻结场景内有来源对应的候选，或评审场景补充方案；后者涉及场景结构和数据变更，须单独说明与确认。不能仅补一个名称就将已确认的开放顶棚当作封闭建筑。面试案例沿用 Q17，不另建案例。

## 2026-11-25 实施记录

### 已接入

第一批增加固定官方资源准备、Baylands 正式启动参数及对应相机桥，保留 default 和 m7-warehouse。第二批在现有 UI 增加真实地理底图、PX4 全局位置和局部参考订阅、标记确认及原点重置拒绝。第三批用单入口装配原有服务；地图确认只生成可见文本和确认令牌，不创建另一套任务调度器。

导航数据流：

```text
[PX4] --VehicleGlobalPosition、VehicleLocalPosition--> [MapState]
[MapState] --位置与局部参考 JSON--> [本地 HTTP 服务]
[地图界面] --WGS84 标记、名称、相对 Home 高度及任务原文--> [本地 HTTP 服务]
[本地 HTTP 服务] --可见任务文本、确认令牌--> [任务输入框]
[任务输入框] --用户再次发送的已确认文本--> [AgentBridge]
[AgentBridge] --文本原样输入--> [ros_agent_srv.main]
```

后续仍使用 SPEC 第 4 节的主链与 Safety。退出地图确认状态的普通文本仍属于原有人工输入，不冒称受地图确认约束的指令。

### 已验证

- `ground_01`：完整官方 ZIP 已获取，但归档内部 `model://baylands/...` 未解析，启动超时；未起飞。补充本地模型别名及资源搜索路径后继续验证。
- `ground_02`：世界和相机桥已启动；PX4 初始化局部参考含 NaN，地图订阅进程因 JSON 拒绝 NaN 退出。修复为 null 并保持未就绪，未用零坐标替代。
- `ground_03`：正式仿真、相机桥、地图位置订阅及 WorldState 入口真实地面通过。取得 1280×960 RGB 图像、park 场景响应、有效全局/局部位置和未解锁落地状态。采样时全局位置相对官方原点北向 -0.1092m、东向 0.0141m；只说明该采样位置，不代表整个场景地理配准精度。
- `task_01`：整套服务装配时，既有系统 OpenCV 与 venv NumPy 2 混用，检测进程退出；未进入飞行。按既有 M6 隔离方式将检测器的系统依赖放在前面，并增加启动前检测器检查。
- `task_02`：相机桥先创建 Gazebo clock 话题，冻结 PX4 据此误判世界已经启动并持续等待。正式装配改为先等 PX4/Gazebo 完成启动，再启动桥与业务节点。`task_03`–`task_05` 因前轮后台清理尚未完成或 XRCE 遗留被实例保护拒绝，未起飞；清理改为先 TERM 本轮进程组，给仿真入口保留回收其子进程的时间。
- `task_06`：实际 HTTP 地图确认、真实 DeepSeek 调用、Safety、PX4/Gazebo、拍照和检测已执行；RTL 已落地上锁，但模型随后追加 land，被 Safety 以 INVALID_COMMAND_SEQUENCE 拒绝，序列报告失败。核对后端 RTL 的完成条件后，仅补正 Registry 工具说明，明确 RTL 成功已经落地上锁，不改变 Safety 或执行行为。人物照片中一个候选框对应配置人物，另一个位于树木区域；不以 detection_cnt=2 声称真实两个人。`task_07` 在前轮清理期间被实例保护拒绝，未起飞。

原始证据：`artifacts/baylands/ground_01/` 至 `ground_03/`、`task_01/`；采集源码位于同一 artifacts 根目录的 `test_temp_*` 文件。Ground 使用真实传感器和正式启动路径，无模型调用、检测或飞行；ZIP 测试使用小型测试归档，不属于 SITL。树叶旧材质在 Harmonic 下呈黑色，未将截图称为照片级真实还原。

本轮补充验证使用实际 PX4 参数接口将速度限制与 Safety 示例匹配，并临时设置低空 RTL 参数；前值、运行读数和恢复读数保存在对应任务目录。参数设置不是飞控或检测替身。

### 仍待验证

园区内多个地标与当前地图影像的对齐误差、浏览器人工点击全流程、无目标场景检测效果、全区域覆盖及 YOLO 接入尚未验证。当前标记由用户指定位置，不包含原始地名的自动检索或自然语言定位泛化。

### 完整任务复验 task_08

`task_06` 的实际指令保持不变，只在 Registry 补正 RTL 的既有完成语义：后端本来就等待返航、落地及上锁，不改变实际动作或 Safety。原始指令仍含“然后返航降落”，没有为了通过而删掉需求或改成固定行为。

通过实际本地 UI HTTP 接口确认 WGS84 标记，生成北向 0m、东向 3m、相对 Home 高度 1.5m 的目标上下文。确认本身未派发飞行；再次发送后由真实 DeepSeek、Agent、序列执行器、Safety 和 PX4/Gazebo 完成 `takeoff / goto / capture_photo / inspect_image / rtl`，五步全部成功，独立状态确认落地且未解锁。标记由脚本经实际 HTTP 接口选择，浏览器执行了真实页面渲染和截图，但不是人工鼠标点击证据，也不是未经坐标上下文的自然语言地名解析。

照片元数据的实测局部位置为北向 0.3066m、东向 2.1953m，距确认目标约 0.8612m，在本轮 1m 到点半径内。该位置是选图时最近接收的位置，不是经同步插值得到的曝光精确位姿。全局位置采用 PX4 估计报文，未由场景人物真值替代。

场景通过正式配置入口加载已有 `m6_person`。真实图片有人，HOG 返回两个候选框；其中一个覆盖人物，另一个位于背景，存在误检，不能报告“两个人”或一般准确率。只验收指定观察点的检测调用、图片与结果交付，不验收整片区域无人或目标精确定位。

原始记录位于 `artifacts/baylands/task_08/`：`test_temp_confirmation.json`、`human_inputs.jsonl`、`agent.jsonl`、`safety.jsonl`、`world.jsonl`、`behavior_results/`、`photos/`、`test_temp_map_ui.png` 和 `test_temp_result.json`。前一轮失败和启动拒绝记录全部保留。后台 INT 忽略导致前轮清理耗时，已改为 TERM 本入口持有的进程组并有界等待；没有按进程名清理用户其他运行环境。

相关检查：资源拒绝/修复、地图方向/非法值/过期/参考重置、原 UI 回归及动作契约共 20 项通过；修改文件 Ruff、JavaScript 与 Bash 语法检查通过。这些检查与上面的真实 SITL 证据分开报告，不合并成算法准确率或系统评测成绩。

## 2026-11-27 演示中断调查

本轮正式启动和地图定位已就绪，辅助 Chrome 截图先超时，尚未发送任务。随后宿主机 `systemd-oomd` 在 13:55:13 因用户会话持续内存压力终止 Chrome 的 24 个进程；13:56:14 再终止演示所在终端 cgroup 的 24 个进程。该终端组在两次日志中的内存占用分别为 8.8G、10.2G；这是整组用量，不能归为 Gazebo 单进程 RSS。系统可用物理内存约 15 GiB、swap 4 GiB；日志阈值 50% 表示内存压力，不表示内存使用率达到 50%。

本轮没有 `human_inputs.jsonl`、Safety 派发或动作报告；最后状态为落地且未解锁。Chrome 的 13:55:14 SIGTRAP 报告晚于第一次 OOM 终止，不能仅据该报告认定浏览器自身缺陷。NVIDIA 句柄警告在本轮启动前已存在，未找到其直接导致本次退出的证据。

证据保存在 `artifacts/baylands/sessions/20261127T054953643548026Z/`，包括 `test_temp_oomd.log`、`world.jsonl`、`ui.log` 和地图确认结果。当前只确认内存压力与整组终止，未采集各子进程的历史用量，尚未确定内存增长来源。既有桥梁任务停用额外 UDP 推流的规避经验见 [桥梁记录](bridge_demo.md#桥梁采集执行记录2026-11-25)；下一次应先复用该经验核对运行配置并采集内存曲线，再决定是否恢复演示，不能将本轮故障写成已修复。

## 2026-11-27 Gazebo 地面内存对照

复用冻结 Baylands、`x500_mono_cam`、PX4、XRCE 和非 lazy ROS 图像桥，不启动模型或业务服务，不提交飞行。每 5 秒采样本轮唯一 `GZ_PARTITION` 所属进程的 RSS/PSS、系统可用内存、swap 和内存 PSI。提前停止条件为进程 RSS 合计超过 4 GiB、系统可用内存低于 3 GiB，或系统 full PSI avg10 超过 10%；只回收本轮进程。RSS 合计可能重复计算共享页，不等同于 cgroup 用量，故另保存 PSS。

第一次通过正式仿真入口传入 `GZ_SIM_SERVER_CONFIG_PATH` 的两组都增长并提前停止。核对冻结 `gz_env.sh`，发现 PX4 会无条件覆盖该变量，所谓停用组并未真正停用，不能算有效对照；失败记录 `original/`、`without_udp_stream/` 保留。随后用独立 Gazebo 加 PX4 standalone 模式重做两组，运行时同时核对 Gazebo 的实际配置路径和进程映射中是否加载 `libGstCameraSystem.so`。两个有效配置副本仅相差这个插件。

| 有效对照 | Gazebo 进程 RSS | 结束原因 |
|---|---|---|
| `verified_original`，确认加载推流插件 | 就绪后的采样从 2341.7 MiB 增至 3952.0 MiB，15.11 秒增加约 1610 MiB；PSS 同步增长 | 启动约 30 秒时整组 RSS 达 4104.8 MiB，主动停止 |
| `verified_without_udp_stream`，确认未加载推流插件 | 同期起始采样 2602.793 MiB，最后 2602.801 MiB | 就绪后观察 120 秒完成；整组峰值 2752.2 MiB |

停用组实际 15 秒订阅收到 206 帧 1280×960 RGB 图像，PX4 报告落地且未解锁。两组 full PSI avg10 峰值均为 0，主动保护未等到系统 OOM；结束后没有本轮遗留进程。相机证明来自 `verified_without_udp_stream/test_temp_camera_state.json`，不是被提前回收的无效停用组（该组探针收到零帧）。

该对照支持本轮持续增长与额外 GStreamer 推流路径有关，停用后短时规避有效；未定位插件内部具体分配位置，不代表长期稳定性或正式任务回归。正式 Baylands 启动入口尚未修改，不能直接通过原入口传该变量冒称已停用。后续如接入规避，须保留实际配置和插件核验。

完整采样、运行日志、实际配置副本、比较与清理结果位于 `artifacts/baylands/memory_20261127/`，汇总为 `test_temp_verified_results.json` 与 `test_temp_comparison.json`。本轮只有地面资源测试，无 Agent/飞行成功证据。

### 提高停止线后的原配置复测

用户要求取消 4 GiB RSS 停止线、保留约 1 GiB 系统可用内存后，再测一次原推流配置。沿用已核验的独立 Gazebo/PX4 地面启动，每秒采样；系统可用内存低于 1 GiB 或 full PSI avg10 超过 10% 时停止，不启动模型、浏览器或飞行任务。

`verified_high_limit_1gib` 在启动后 102.11 秒采到可用内存 955.5 MiB，触发 `system_available_below_1gib`，约 104.29 秒完成清理。整组 RSS 达 11078.4 MiB，其中 Gazebo RSS 11015.1 MiB、PSS 10260.0 MiB，实际加载推流插件。swap 从 1595.4 MiB 增至约 4095.8 MiB，接近全满；full PSI avg10 峰值为 0.18%，没有靠压力阈值提前结束。

测试后系统可用内存恢复到 11142 MiB，无本轮进程遗留；相应时段 `systemd-oomd` 和内核未发现 OOM 终止记录。本轮证实取消早期 RSS 上限后内存仍持续增长，未观察到平台期；保留 1 GiB 是本次主动退出策略，不是可以保证任何负载下均不崩溃的界限。正式入口未改。

每秒采样、停止原因和脚本保存在 `artifacts/baylands/memory_20261127/verified_high_limit_1gib/`、`test_temp_high_limit.py` 和 `test_temp_high_limit_results.json`。

### 推流内部原因定位

继续使用地面诊断，不修改冻结 PX4 源码或正式启动入口。在本轮独立进程通过临时 `LD_PRELOAD` 库记录 `appsrc` 队列属性、各阶段帧数和 GStreamer bus 错误；诊断数据只写 artifacts。第一次转发函数解析失败导致诊断进程崩溃，该轮 `verified_gst_trace` 无效，保留日志；显式解析 libgstapp 后继续。线程栈采样与主动读取原插件未消费的错误消息均属于诊断介入，不冒称无插桩性能测试。

有效 `verified_gst_bus` 得到 NVIDIA 编码器错误 `Selected preset not supported`，随后 `appsrc0` 与 `queue0` 报 `streaming stopped, reason not-negotiated (-4)`。宿主机为 RTX 4060 Laptop GPU、驱动 595.99.02、GStreamer nvcodec 1.24.2；冻结插件对 `nvh264enc` 硬编码 `preset=2`，本机枚举为 `hq`。本轮确认这个实际配置被拒绝，未扩展为所有驱动/GPU 均不支持或必须升级某个版本的结论。

冻结代码只在创建 NVIDIA encoder 返回空时回退软件编码，没有在后续格式配置失败时回退，也未处理 bus 错误停止生产帧。实际推帧仍返回 `ok`，但编码输出为零，`appsrc` 中队列增长到 432 帧、1592524800 字节。其属性为 `block=false`、`leaky-type=none`、`max-buffers=0`；虽然 `max-bytes=200000`，生产者不响应 `enough-data`，该值不能自动形成硬内存上限。1280×960 RGB 每帧 3686400 字节，约 30 帧/秒对应约 105.5 MiB/秒，与 RSS 增速相符。这是未消费的帧积压，不是本轮已证明的 GstBuffer 引用泄漏。

两次单因素干预验证：`verified_gst_relative_pts` 仅把 buffer PTS 改为 pipeline running-time，队列仍增至 432 帧，未消除问题；`verified_gst_software` 仅在配置中加 `useCuda=false`，原时间戳、UDP、队列设置均保留，45 秒就绪后观察完成，x264 编码输出 1364 帧，UDP sink 收到 6628 个 RTP buffer。Gazebo RSS 在有效采样间从 1873.359 增至 1873.371 MiB，appsrc 无持续积压，整组峰值 2033.0 MiB。RTP buffer 数不是图像帧数；本轮未另验证接收端解码、画质或正式飞行任务。全部测试回收后没有遗留 PX4/XRCE/Gazebo 进程。

因此当前可确认的链路为：不支持的硬件编码预设导致管线停止，生产线程未感知错误且队列无有效背压/丢帧策略，持续压入 RGB 图像耗尽内存。正式修复应分别处理编码失败回退/停止和队列有界两层问题；本轮只做诊断与临时对照，尚未实施正式修复。

诊断源码和提炼记录在 `artifacts/baylands/gst_diagnosis_20261127/`（`test_temp_findings.json`）；各轮日志、内存采样、配置和停止结果位于 `artifacts/baylands/memory_20261127/verified_gst_*`。appsrc 行为依据 [GStreamer API](https://gstreamer.freedesktop.org/documentation/applib/gstappsrc.html)，时间基准依据 [时钟说明](https://gstreamer.freedesktop.org/documentation/application-development/advanced/clocks.html)；本机枚举以实测 gst-inspect 为准，不照搬新版文档的枚举值。

### 旧 NVENC 预设的兼容方案验证

NVIDIA [SDK 13.1 弃用说明](https://docs.nvidia.com/video-technologies/video-codec-sdk/13.1/deprecation-notices/index.html)明确从驱动 590 起移除旧 NVENC 预设（包括 HQ），与本机 595.99.02 拒绝旧 preset 的现象一致。宿主机 `gst-inspect` 显示旧 `nvh264enc` 只有旧预设枚举，而已安装的 `nvcudah264enc` 支持 `p1`–`p7`，默认 `p4`；因此不能只给旧 element 改成 `p4`。

通过 `videotestsrc num-buffers=60 ! video/x-raw,format=NV12,width=1280,height=960,framerate=30/1 ! nvcudah264enc preset=p4 ! fakesink sync=false` 实际编码正常到达 EOS、退出码 0。证据为 `artifacts/baylands/gst_diagnosis_20261127/test_temp_modern_nvenc.log` 和对应 JSON。此证据只证明现代硬件编码器在本机可用，不是 Gazebo 插件接入、UDP 接收端或正式飞行验证；正式插件尚未替换。后续可优先迁移新 element/预设并核对其他属性、输入格式和故障回退，另处理队列有界，避免今后其他编码错误再次耗尽内存。

## 文件职责

## 推流修复实施范围

用户已授权修复后按剩余 2 GiB 再测。本批唯一目标是消除编码配置失败后的无限图像积压：项目内保存冻结源码补丁与构建脚本，构建产物放 artifacts；Baylands 正式仿真入口把本项目插件路径放在上游路径之前。冻结 PX4 源码和其他世界入口不修改，不增加软件依赖。现有证据已覆盖故障复现和软件编码规避；新增验证针对修复插件的实际硬件编码、编码错误停止、队列有界及正式启动路径加载。

风险是同名插件路径选择和新编码器属性兼容；须核对实际加载路径、真实图像与编码输出，并以故障注入验证错误处理。回退时移除 Baylands 的项目插件路径选择即可恢复原冻结插件，但已知原配置会增长，不把回退作为稳定运行方案。正式测试不飞行，每秒采样，系统可用内存低于 2 GiB 或 full PSI avg10 高于 10% 时提前停止，只清理本轮进程。

### 已实施与验证

`scripts/ros2_px4/gstreamer_fix.patch` 将硬件编码迁移为 `nvcudah264enc` 的命名预设 `p4`、低延迟和 CBR；现代 encoder 无法创建时回退 x264，运行中 bus 错误/EOS 或推帧失败则停止推流。appsrc 与两级 queue 均限制为两帧并丢弃旧帧；PTS 交由 appsrc 按 pipeline running-time 生成。补丁由 `build_gstreamer_plugin.sh` 校验冻结 CPP/HPP 哈希、复制构建，Baylands 正式 `start_simulation.sh` 前置项目插件路径。实际 Gazebo 映射确认仅加载项目构建产物，原 PX4 源码和库未覆盖。

`fixed_production_2gib` 使用正式仿真入口、原默认 server.config、真实 GPU 编码及相机桥，不使用诊断预加载库。就绪后观察 180 秒，整组峰值 RSS 3010.4 MiB，热身后 Gazebo RSS 从 2857.602 到 2857.602 MiB，PSS 未增长；系统可用内存最低 8538.9 MiB、full PSI avg10 为 0，未触及 2 GiB 停止线。独立 ROS 探针收到 174 帧 1280×960 RGB 图像并确认落地未解锁；独立 GStreamer UDP 接收器真实解码 26 帧 1280×960 图像后 EOS 正常退出。最初混合 ROS/GStreamer Python 探针退出 139，原因未定位，未作成功证据；改用两个独立进程验证，不据此声称混合探针已修复。

`fixed_fault_2gib` 及补齐自动相机采样的 `fixed_fault_2gib_02` 均从正式入口启动，使用临时诊断库阻塞 appsrc 消费线程 5 秒，然后在第 300 次推帧时向真实 bus 注入 ERROR 消息。阻塞期间 appsrc 始终不超过 2 帧、7372800 字节；恢复消费后真实 GPU 编码继续。注入错误后正式插件打印 `GStreamer stopped` 并停止推帧，后续内存稳定/回落。第二轮自动探针在错误后收到 218 帧 ROS 图像并确认落地未解锁。该证据验证合成运行时错误处理，不是再次验证驱动真实失效时的软件自动切换；运行错误策略是停止推流。第一轮结束后才启动的额外探针收到零帧，该探针不作为故障后相机证据。

所有地面进程均回收。相关 20 项现有回归通过，Bash 语法和 `git diff --check` 通过；没有改 Safety，也没有执行 Agent、LLM 或飞行演示。三分钟观察不能证明长期无泄漏。原始采样、实际加载路径和接收端证据位于 `artifacts/baylands/memory_20261127/fixed_production_2gib/`、`fixed_fault_2gib/`、`fixed_fault_2gib_02/`；故障注入、辅助探针及混合探针失败记录位于 `artifacts/baylands/gst_fix_20261127/`。

### 修复后的完整飞行与资源采样

用户随后授权实际飞行并判断内存/显存容量。`flight_memory_20261127_01` 使用正式 `start_baylands_task.sh` 装配真实模型、Agent、Safety、PX4/Gazebo、图像桥和 CPU HOG，沿用此前指令及经 HTTP 确认的北 0 米、东 3 米、高 1.5 米观察点。真实模型生成 `takeoff / goto / capture_photo / inspect_image / rtl`，五步全部成功；独立状态确认最终落地、未解锁。每秒资源采样中有 19 个解锁状态样本，观察到东向约 3.27 米和 NED z 约 -1.70 米，足以区别只有服务返回而未实际飞行。本轮不是浏览器人工点击证据，未接入 YOLO 或本地大模型；HOG 返回的两个候选框不能直接当作人数。

| 本轮指标 | 实测值及口径 |
|---|---|
| 整机内存占用峰值 | 8033.5 MiB（7.85 GiB），按 `MemTotal - MemAvailable`，含桌面及已有程序 |
| 整机可用内存最低 | 7752.2 MiB（7.57 GiB） |
| 本轮进程 PSS 合计峰值 | 3034.7 MiB（2.96 GiB），按共享页比例分摊 |
| 本轮进程 RSS 合计峰值 | 4330.7 MiB（4.23 GiB），会重复计共享页，不能当独占用量 |
| Gazebo 单进程 RSS 峰值 | 2854.3 MiB（2.79 GiB） |
| 整机显存峰值 | 2434 MiB（2.38 GiB）；启动前 1135 MiB，含桌面而非 Gazebo 独占；实测显卡总显存 8188 MiB |
| 解锁期间整机显存峰值 | 2421 MiB |

测试继续保留可用内存 2 GiB/full PSI avg10 10% 停止线，若触发则先中断任务并经原 Safety land 服务恢复；未触发此路径，不将其算作已验证恢复能力。全程 full PSI avg10 为 0，系统 OOM 日志没有本轮强杀，参数读回恢复记录保留，最后清理完成没有遗留仿真。监测含启动、模型请求、飞行、落地后 15 秒，约 109 秒；不能由一次短途成功推断多机、大型场景、长时运行或训练所需资源。

依据为 `artifacts/baylands/flight_memory_20261127_01/` 下的 `test_temp_resource_summary.json`、每秒 `test_temp_samples.jsonl`、`test_temp_flight_analysis.json`、正式 Trace、行为报告和照片。启动本身不提交任务；辅助客户端通过真实 HTTP 地图确认后提交原文，无固定 LLM 响应或飞控替身。

### 可见窗口演示

用户要求可见演示后，`visible_demo_20261127_01` 在同一正式入口基础上额外启动真实 Gazebo GUI 和浏览器任务页面，先保存并检查窗口截图，再开始同一地图观察点任务。真实模型生成并完成五个动作，最终落地未解锁。只录制 Gazebo 窗口，原始连续录像 `baylands_demo.mp4` 为 74.65 秒；`baylands_flight.mp4` 只截取起飞前后约 32 秒并缩放至 1600 宽，无合成飞行动作或文字覆盖。两份视频均保存，已实际打开回放；地图确认仍由辅助客户端经 HTTP 提交，不称为人工点击演示。

含 GUI、浏览器及录制时，整机内存峰值 9791.4 MiB（约 9.56 GiB），系统可用内存最低 5994.2 MiB，整机显存峰值 3970 MiB（约 3.88 GiB）。这些数值不同于上一轮无 GUI 测量，不把无 GUI 显存峰值当作可见界面的需求。2 GiB 停止线未触发，最后仅清理本轮环境，录像回放独立于已停止的仿真。完整日志、照片、参数恢复、录像和每秒采样位于 `artifacts/baylands/visible_demo_20261127_01/`；无业务代码变更。

- `configs/baylands/resources.json`、`scripts/ros2_px4/prepare_baylands.py`：固定来源、校验及本地缓存。
- `scripts/ros2_px4/start_simulation.sh`、`start_camera_bridge.sh`、`configure_m6_scene.sh`：Baylands 世界、相机和既有目标资产接入。
- `scripts/operator_ui/map_state.py`、`map_target.py`：飞控地理状态和确定性目标转换。
- `scripts/operator_ui/server.py`、`map.html`、`map.js`、`index.html`、`app.js`：地图展示、显式确认及任务输入。
- `scripts/start_baylands_task.sh`：正式装配入口，启动本身不提交任务。
- `src/flight_agent/components/skills/registry.py`：补正 RTL 既有完成语义的工具描述。
- `tests/test_baylands_preparation.py`、`tests/test_map_target.py`：外部资源与坐标边界检查；原 UI 和动作契约复用已有测试。
- 本计划、`SPEC_DEV.md`、运行手册及面试笔记：分别记录事实、导航、操作和真实开发问题。
