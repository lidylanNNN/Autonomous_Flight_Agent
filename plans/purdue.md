# 普渡大学校园场景接入

## 目标

按用户 2026-12-02 的选择，将普渡大学校园作为楼顶人员检查的候选场景，保留原任务与 Agent、地图、Safety 职责。先完成场景资源和地面加载核对，不发飞行动作。

## 现状

选定来源为 `kpant14/gnss_multipath_plugin` 的 `models/purdue`，版本、下载地址、哈希及许可状态统一见[资源清单](../configs/purdue/resources.json)。是否可用以本地资源及加载证据为准。

上游世界为 GNSS 实验配置，包含 Classic 插件并将重力设为零，不能原样作为当前 PX4 飞行世界。现有项目地图入口还限制在 Baylands，选定校园不代表地图已切换或建筑已配准。

## 约束

不修改冻结 PX4 checkout，不覆盖 Baylands 资源和入口。大型资源与原始调查放在 `artifacts/purdue/`。保留来源版本和文件哈希；上游原作者 MIT 许可不能直接当作新增校园资产已明确授权的证据，模型许可另行核对。

楼高、地理参考、出生点和建筑名称须由实际模型与来源核对，不由示例参数或截图猜测。未完成地图配准前不向正式查询目录填入校园地点。

## 实施任务

1. 准备校园静态场景：校验选定归档及依赖，保留原模型，使用项目内的 Harmonic 世界包装；采用正常重力，剥离实验插件，不启动 PX4 或派发飞行。
2. 在场景可加载后核对一栋建筑的屋顶、地理对应和周边开阔出生点，再接入仿真启动与相机入口。
3. 按核对结果接入现有地图位置校验及查询目录。具体公共接口或契约变更另批说明，不在资源准备中顺带改动。

## 验证

第一批校验归档 Git blob、SHA256、解压路径及网格引用；检查生成 SDF 并启动独立 Gazebo 服务取得实体、几何和运行日志。该证据不计为相机、PX4 或 Agent 任务闭环。已有 Baylands 测试用于后续启动入口变更的回归，不为纯调查新增镜像单测。

## 回滚

停止本批单独创建的 Gazebo 实例，撤回新增的校园准备文件即可。Baylands 原入口继续保留；不得将换场景写为原楼顶任务已验收。

## 第二批范围（2026-12-03）

唯一目标是将可追溯的建筑对应及候选出生点固定到校园场景。原模型坐标尚未与真实地图对应，直接启动地图或飞机会产生位置错配。本批仅修改校园资源清单、世界位姿和地理参考、准备脚本的一致性校验，以及相应测试和记录；不接 Agent、相机或正式地点目录。

先用当前原始 OSM 与上游 GNSS 参考核对固定 -40 米东向平移，再从 Stewart Center、Haas Hall 的地面边界控制点估计残余平移，仅校正平移、不拟合旋转和比例。University Hall、Grissom Hall 等建筑不参与参数估计，用于独立检查。模型近似和地图版本差异使该变换不能作为整个校园的精确测绘保证。

地理参考的仿真 elevation 沿用上游插件的 0，不冒称校园真实海拔。新配置仍标记地图/飞行未接入；回滚至 `52f9974` 的校园配置与脚本即可恢复第一批静态世界，不撤回先前提交或原始证据。

## 第三批范围（2026-12-03）

唯一目标是从现有仿真入口启动校园中的真实飞机，并取得未解锁落地状态、有效 GPS 及新相机帧。扩展 `start_simulation.sh --world purdue` 和相机桥同名世界选项，在校园世界添加机型所需的原生传感器系统；不接 Agent、地图 UI，不派发飞行动作。

冻结 `px4-rc.gzsim` 生成飞机时仅解析位置三项，会忽略出生点配置的朝西航向。因此校园启动先由操作脚本按完整位姿生成 `x500_mono_cam_0`，再以 standalone 和既有模型名让 PX4 连接。入口持有 Gazebo、PX4、XRCE 进程，拒绝复用其他实例，退出时仅回收本轮进程组；相机桥仍须等仿真就绪后启动，避免提前出现 clock 话题。

新增价值是检出完整位姿未生效、世界有场景但无传感器、地面状态/GPS/图像未就绪等装配错误；已有资源拒绝与修复检查继续复用。核对真实入口及实际状态，不用静态 shell 断言代替运行。回滚只撤回本批校园启动分支、桥选项及传感器系统，保留已核对的建筑和起点配置。

## 第一批结果（2026-12-02）

独立场景准备已交付：[准备脚本](../simulation/scripts/prepare_purdue.py)校验归档长度、SHA256、Git blob 和解压边界，恢复损坏的展开文件；[Harmonic 世界](../simulation/worlds/purdue.sdf)只包含静态校园、光照及原生基础插件。源模型视觉和碰撞均偏移 z=-3.5 米，世界整体抬升 3.5 米使平面地面为零；没有沿用上游实验世界的水平 -40 米平移，也未宣称地理配准成立。操作见[独立查看手册](../docs/runtime_setup/purdue.md)。

已核对源归档内两个 DAE；建筑含 3932 个顶点、5602 个三角面，最高 z=48.8 米。近水平面启发式筛出 103 个屋面连通片，不是 103 栋建筑；一栋建筑可能包含多个片。纹理引用共 81 项，本地文件均存在，但没有取得实际渲染或相机证据。

Gazebo 8.15.0 真实服务进程返回 campus、terrain、buildings 实体。第二次独立加载在模型坐标东 236.6243、北 -294.3630 米的屋面投放半径 0.1 米的动态测试球，初始球心为屋面上方 2 米。该屋面 z=15.50789 米，2 秒后球心 z=15.58785 米，与屋面加球半径相差约 0.02004 米，在本次 0.03 米判据内。只证明该点有实际碰撞支撑，不证明全部屋顶、无人机降落、屋面可通行或相机覆盖。

证据：[静态实体结果](../artifacts/purdue/ground_01/test_temp_result.json)、[校园离线总览](../artifacts/purdue/ground_01/test_temp_campus.png)、[几何统计](../artifacts/purdue/ground_01/test_temp_geometry.json)、[碰撞探针结果](../artifacts/purdue/ground_02/test_temp_result.json)。两次真实服务运行使用独立 partition，均已结束本轮进程；无 PX4、ROS、LLM、相机或飞行。

资源拒绝/修复与原 Baylands 准备回归共 6 项通过，Ruff 和带 `SDF_PATH` 的 `gz sdf -k` 通过。首次 pytest 将测试 helper 当作用例收集而失败，已排除 helper；首次 SDF 检查缺少解析器资源路径而失败，首次服务启动被沙箱日志和网络接口权限拒绝。失败与成功证据分开保留，未以首次结果计通过。

第一批结束时 `reference`、`spawn_pose` 为空，`flight_ready`、`map_ready` 为 false；尚未接入项目仿真启动、相机及任务入口。上游 fork 没有独立 LICENSE 文件，模型许可仍未确认，不因本地加载通过就填写已获授权。

## 第二批结果（2026-12-03，基线 52f9974）

用户已实际打开并确认校园界面可用，随后主动关闭窗口；此前图形进程退出不能归因为显卡警告。本批不据此推断机载相机已可用。

### 来源与配准

从 [OSM 官方 API](https://www.openstreetmap.org/api/0.6/map?bbox=-86.919,40.421,-86.903,40.434)取得原始地图。原始 XML、下载文件时间和 SHA256 保存在本轮证据目录及 manifest；OSM 数据按 [ODbL 与署名要求](https://www.openstreetmap.org/copyright)使用。当前场景参考、模型平移和候选出生点统一维护于[资源清单](../configs/purdue/resources.json)，准备入口额外拒绝清单与世界数值不一致。

上游 GNSS 插件原点配合其 -40 米东向平移能对应建筑群，但仍有共同残差。选 Stewart Center（way 117146484）、Haas Hall（way 117147168）作为控制建筑：使用 8 米内的最近地面边界顶点配对，从 60 对中保留距初始中位偏移 0.75 米内的 37 对，再取坐标中位数。估计水平平移为东 -35.9974、北 -1.5561 米，写入配置时取到 0.1 米；没有拟合旋转、比例或改变源模型形状。

当前 OSM 可能比源模型多出边界点、扩建部分或相邻建筑。所有配对及被排除点均保留，不能将最近顶点配对残差当作测绘真值；例如独立建筑 Purdue Student Union 仍有明显局部差异。变换不能作为整个校园的精确配准保证。

### 选定建筑与起点

独立目标选为 **University Hall (UNIV)**，OSM `way 158307901`、版本 7；该楼没有参与平移参数估计。代表点采用闭合轮廓去除重复末点后的顶点均值，约纬度 40.4252702583、经度 -86.9151928833。名称来自原始 OSM 标签，尚未添加人工别名或写入正式查询目录。

0.25 米网格中心采样下，该楼轮廓与模型投影交并比为 **0.97654**，投影面积中心差约 **0.2319 米**；另一个独立建筑 Grissom Hall 的交并比为 **0.98567**。这支持本批确认目标建筑的对应关系，不代表 GPS 定位精度或实际外墙误差。

候选出生点在目标东侧，面朝西。离模型最近建筑水平投影约 **19.9481 米**，位于地形三角面内。该点并非已验收的飞机起点：尚未检查真实机型的落地姿态、GPS 和相机视野。世界 elevation=0 沿用上游仿真参考，不是普渡校园真实海拔。

### 验证与证据

独立 Gazebo 真实加载校正后的世界，再分别向候选地面及目标屋面上方 2 米投放半径 0.1 米的动态测试球。两秒后球心分别为 z=0.08010 和 z=14.20418 米；对应地面/屋面为 z=0 和 z=14.12421 米，两处球心均在预期支撑高度的 0.03 米范围内。只证明两处模型的碰撞支撑；不证明人员布局、无人机落地或飞行安全。

核对目录为 `artifacts/purdue/georeference_01/`：[原始 OSM](../artifacts/purdue/georeference_01/test_temp_map.osm)、[控制点与独立检查](../artifacts/purdue/georeference_01/test_temp_control_points.json)、[建筑叠加图](../artifacts/purdue/georeference_01/test_temp_calibrated_buildings.png)、[目标与起点图](../artifacts/purdue/georeference_01/test_temp_target.png)、[目标来源](../artifacts/purdue/georeference_01/test_temp_target.json)。Gazebo 实际支撑记录见 [ground_03 结果](../artifacts/purdue/ground_03/test_temp_result.json)。

准备脚本与 Baylands 回归共 **8 项通过**；实际 CLI、Ruff、SDF 检查及 `git diff --check` 通过。新增两项覆盖世界与清单的参考/位姿漂移，已有四项校园拒绝/修复检查继续复用。初始未校正对照中，局部窗口没有模型面时出现空集合均值和 NaN；后续比较将缺失中心差保存为 null，未使用该错误值估计参数。

本批没有 PX4、ROS、LLM 或飞行动作，Gazebo 核验实例已关闭。`reference` 和候选 `spawn_pose` 已写入配置，但 `flight_ready`、`map_ready` 继续为 false：仿真启动、地图位置校验、相机和 Agent 入口尚未接入。下一批在正式仿真入口接上该配置，验证真实飞机地面状态与相机，再推进观察位置与人物布局。

## 第三批结果（2026-12-03，基线 3fb4f3d）

用户授权后，重新核对旧 MicroXRCEAgent 的 PID、进程名和启动时间，再终止该实例。从正式 `start_simulation.sh --model x500_mono_cam --world purdue` 启动真实 Gazebo、PX4、XRCE，等待 PX4 启动成功后运行正式校园相机桥。没有 Agent、LLM、飞行服务或控制指令；全过程只做地面检查。

### 已通过与未通过

| 检查 | 实际结果 |
|---|---|
| 起点与 GPS | 实际模型在东 -240、北 -275 米，朝西；GPS 换算位置与预设差约 0.71 米，全球/局部位置有效 |
| 落地与解锁状态 | landed=true；采样期间未出现 ARMED，结束状态为 DISARMED |
| 相机 | 连续递增时间戳，1280×960 rgb8，取得非空地面画面 |
| 航向一致性 | **未通过**：实际朝西，PX4 估计偏约 21.13°；不能据此进入飞行验收 |

地面图片只能证明相机链路和地面视野，不证明屋顶覆盖、人员检测或任务入口已接入。`flight_ready`、`map_ready` 继续为 false。未验收所有解锁前检查，也没有起飞。

### 排错与对照

显式指定校园磁场后，地面复验仍有约 21° 航向差，未解决问题；该次世界、清单、准备脚本和测试改动已全部撤回。Gazebo 的磁力计系统会按地理坐标更新磁场，不能把世界默认磁场差异直接认作根因。源代码线索见 [Gazebo Magnetometer](https://github.com/gazebosim/gz-sim/blob/gz-sim8/src/systems/magnetometer/Magnetometer.cc)；分支源码不代替本机二进制的完整行为验证。

读取本机 ULog 发现继承的 `CAL_ACC0_XOFF=0.5502935`，静止时估计俯仰约 -3.25°。保留同一生产入口，单次通过 PX4 已有环境变量覆盖将三轴加速度计偏移归零；估计俯仰降至约 -0.006°，航向差降至 **13.55°**。这证实旧校准影响了姿态和航向，但没有解释全部航向偏差；当时剩余磁力计坐标/模型兼容性尚未定位；后续只读复算结论见下节，修复仍未实施。

对照前保存两个参数文件，关闭本轮进程后逐字节恢复并核对 SHA256；未修改冻结 PX4 源码或提交持久飞控参数调整。后续应先解决校准状态的可重复性及下节确认的磁场转换问题，再核验屋顶观察视角；不通过调整航向真值或放宽阈值使验收通过。

### 证据与边界

- [原参数地面结果](../artifacts/purdue/vehicle_ground_03/test_temp_result.json)、[相机图片](../artifacts/purdue/vehicle_ground_03/camera.png)、[模型实际位姿](../artifacts/purdue/vehicle_ground_03/test_temp_vehicle_pose.json)。
- [原参数磁力计数据](../artifacts/purdue/vehicle_ground_05/test_temp_magnetometer.json)及 [PX4 磁偏角](../artifacts/purdue/vehicle_ground_05/test_temp_declination_parameter.txt)。
- [归零对照结果](../artifacts/purdue/vehicle_ground_06/test_temp_result.json)、[ULog 姿态对比](../artifacts/purdue/vehicle_ground_06/test_temp_attitude_comparison.json)；保留的原参数副本位于同目录。
- `vehicle_ground_02` 因采集脚本使用错误状态话题而失败；改为实际 `/fmu/out/vehicle_status_v1` 后取得状态。这是采集错误，不记作业务故障。
- `vehicle_ground_04` 保留显式磁场无效的失败记录；没有用后续基本地面检查覆盖它。

本批新增证据是生产装配后的真实地面状态、相机及校准对照，未新增业务代码或单元测试。所有本轮进程组已退出。下一批唯一目标是定位并修正地面航向偏差，修复方式确定后再更新对应实现和回归。

## 航向原因确认（2026-12-03，只读复算）

本机安装 `libgz-sim8` / plugins 为 `8.15.0-1~noble`。使用对应 [8.15.0 标签源码](https://github.com/gazebosim/gz-sim/blob/gz-sim8_8.15.0/src/systems/magnetometer/Magnetometer.cc)，复算 `vehicle_ground_06` 已保存的真实传感器及 ULog，不再启动仿真或修改参数。

### 已确认机制

1. **旧校准导致姿态倾斜**：前述临时归零对照已证实它使航向误差由约 21.13° 降为 13.55°；旧参数最初由谁、何时写入尚未追溯，不能据此认定是某次操作。
2. **Gazebo 对负经度查表索引错误**：源码第 180–181 行注释要求向下取整，实际使用 `static_cast<int>` 向零截断。当前位置经度约 -86.9148° 被选到 -80° 网格，插值比例再被钳为 0；算出磁偏角 **-9.12758°**。仅换成 floor 的离线对照为 -4.25779°；后者仍与 PX4 磁模型不同，不能将这一处修改视为完整修复。
3. **当前兼容转换使磁偏角符号翻转**：世界未覆盖插件默认 `use_earth_frame_ned=true`，插件将 NED 分量作为 Gazebo 世界向量交给传感器。冻结 PX4 `GZBridge.cpp` 第 253–255 行再按 `(-msg.y, -msg.x, msg.z)` 转换。结合实际模型朝西的旋转，世界东向磁场分量被反号，等效磁偏角由 -9.12758° 变为 +9.12758°。PX4 则按自身模型的 **-4.41738°** 修正磁北方向，二者不一致。

### 数值闭合与验证边界

西向真实航向为 -90°。在归零校准、姿态近水平时，上述链路预测估计航向：`-90° + (-9.12758°) + (-4.41738°) = -103.54496°`。ULog 实际为 **-103.55327°**，差 **0.00831°**。因此剩余约 13.55° 已由查表和坐标转换机制解释，不再只标作“疑似兼容问题”。

复算出的 Gazebo 三轴磁场与已保存输出各轴相差小于 0.001 gauss；现有桥转换结果也与 ULog 的 `vehicle_magnetometer` 在同一误差内。该容差考虑采样时刻不同、噪声及微小姿态差；不是飞行通过阈值。插件保留 gauss 与 PX4 预期单位一致，本次不能把单位名称误导直接判为角度偏差原因。

[复算脚本](../artifacts/purdue/heading_diagnosis_01/test_temp_verify.py)、[数值结果](../artifacts/purdue/heading_diagnosis_01/test_temp_result.json)及同目录固定版本源码保存为证据。源码 SHA256 为 `4c2eab47814932a4df6b6255f46e379b1aa0feb41b248fd0ee13213d56a3016d`。这是源码与实际日志互相印证的根因定位；没有修改安装库或冻结 PX4，尚无修复后地面复验。

## 三因素交叉验证（2026-12-03）

新增价值是把“根因公式吻合”推进到单项与组合改动的反事实比较；仍不改安装库、冻结 PX4 或生产配置。直接从固定版本源码抽取原表及原查表方法，分别编译原实现和仅将截断换成 floor 的实现；结果与前批独立 Python 实现的磁偏角均在 0.0001° 内一致。

### 坐标转换具体问题

Gazebo 世界使用 ENU（东、北、上），原插件默认却将 NED（北、东、下）分量直接设置为世界向量。现有 PX4 桥再转换为 `(-msg.y, -msg.x, msg.z)`；二者组合使真实世界磁场的东向分量反号。ENU 世界向量、机体 FLU 与 PX4 机体 FRD 是不同坐标，不能用一次交换世界轴代替按飞机姿态的变换。

例如飞机水平朝西，正确机体 FRD 磁场应为 `(-E, N, D)`；当前实际链路却给出 `(E, N, D)`。其中 N/E/D 是磁场的北/东/下分量；前向轴符号错误使磁偏角被反向解释。交叉验证中的“一致转换”指世界先使用 `(E,N,-D)` 的 ENU 磁场，再将传感器机体 FLU 按 `(x,-y,-z)` 转成 FRD，并保留 gauss 单位；不是仅在当前姿态手动改一个符号。

使用独立的二维旋转公式，分别检查模型 ENU 航向 0°、90°、180°、270°：原链路都产生 `D_px4 + D_gz` 的航向误差，一致转换都产生 `D_px4 - D_gz`。因此反号不是朝西这个特定姿态才出现。

### 单项与组合结果

以下是水平姿态的离线预测，误差定义为估计航向减去实际航向。坐标列表示整条链路是否一致，不将根因全部归咎于 PX4 某一行。

| 取整 | 坐标链路 | 预测航向误差 |
|---|---|---|
| 原截断 | 原链路 | -13.54496° |
| floor | 原链路 | -8.67517° |
| 原截断 | 一致转换 | +4.71020° |
| floor | 一致转换 | -0.15959° |

单独修正取整，在原链路下改变 +4.86979°；单独使坐标一致，在原查表下改变 +18.25517°，误差跨过零点。这两项有交互，不能把上述改变量当作可直接相加的独立“占比”。两项都一致后的约 -0.16° 来自 Gazebo 旧磁场表与 PX4 磁场模型差异。

加速度计复用已有真实 PX4 对照：原三轴偏移时误差 -21.12847°，三轴归零后 -13.55327°，当前磁场条件下差 **-7.57520°**；不能声称已单独隔离 X 轴。把两次实际 roll/pitch 代入独立倾斜补偿公式，分别预测 -21.20284° 与 -13.54878°，与实测相差约 0.07437°、0.00449°，支持倾斜补偿的解释。

八组合离线矩阵还固定了两次已测姿态，未重新求解 EKF，因此修改磁场后的姿态列只是敏感性分析，不能冒充八组真实 PX4 实验。真实加速度计对照是两次运行，不是多次统计评测；两项磁场修正尚无修改后 SITL 实测。加速度计与磁场条件同样有耦合，不能假定其影响永远为 7.57520°。

[交叉验证脚本](../artifacts/purdue/heading_cross_validation_01/test_temp_cross_verify.py)、[完整结果](../artifacts/purdue/heading_cross_validation_01/test_temp_result.json)及两份编译用 C++ 源码保存在同目录。两份查表程序编译、原链路对实测的断言、四朝向转换断言及独立实现对照均通过；`git diff --check` 通过。没有解锁、飞行或持久参数修改。

## PX4 上游更新核对（2026-12-03）

实际读取 [PX4 当前 main 的 GZBridge.cpp](https://github.com/PX4/PX4-Autopilot/blob/main/src/modules/simulation/gz_bridge/GZBridge.cpp#L539)，已存在对应磁力计处理：标准模式要求 Gazebo 的 `use_units_gauss=false`、`use_earth_frame_ned=false`，按 FLU→FRD 转换并将 tesla 换算为 gauss；同时按磁场量级检测旧模式，保留原映射并明确警告旧模式会使航向错误。它按实际输出量级判断模式，不是按 Gazebo 版本号自动切换。

本机冻结版本 `54f0455ffcd755534539a7cf33a09a20bf71d29d` 没有上述标准模式分支。重试公开提交 API 后，确认对应提交为 [`0462e3a`](https://github.com/PX4/PX4-Autopilot/commit/0462e3a31e7f0a6f6f05a5e094bee8a52e8759ec)，作者日期 2026-09-30，标题为 `fix(gz_bridge): use the corrected Gazebo magnetometer frame and units`，关联 [PR #28877](https://github.com/PX4/PX4-Autopilot/pull/28877)。尚未确认所属发行版；随后成功取得官方补丁，配套配置与模型更新范围见下段。旧经度查表及校准问题不因桥接更新自动消失。本轮没有更新本机 PX4 或生产配置。

最新源码副本及 SHA256 保存在 `heading_cross_validation_01/test_temp_px4_upstream_main_GZBridge.cpp` 和 `test_temp_px4_upstream_source.json`。此前直接建议自行修改 PX4 的顺序不妥，应先评估上游现有更新的适用范围及最小回移方案，再按结构变更流程确认与地面复验。

官方补丁核实：该提交同时修改 `server.config`，将 `use_units_gauss` 和 `use_earth_frame_ned` 都设为 false；桥接按 FLU→FRD、tesla→gauss 处理标准输出，按量级保留旧输出分支并警告。提交还将 gz 模型子模块从 `bb0b9cf974acf4f1bcb5f5fcf80b88841562dea9` 更新为 `a15af9628536914ff7201c992fce5e3cb5d70db9`，其中磁力计噪声随单位切换为 tesla，不能只摘取桥接公式和两个开关而遗漏噪声配置。该修复利用 Gazebo 8.6 已提供的模式，不是依赖新 Gazebo 默认值自动变化。本项目自建世界显式加载插件，升级桥接也不会自动修改世界中的插件参数。官方补丁副本保存在 `heading_cross_validation_01/test_temp_px4_official_mag.patch`；未应用补丁。

## 航向修复实施范围（用户已授权“修复然后继续”）

唯一目标：让正式校园入口的真实飞机地面航向与 Gazebo 位姿一致，同时保持 GPS、落地未解锁状态和相机可用。复用八组合离线证据，新增修复后生产入口复验；不以单测代替实际通过。

实施：保留冻结 PX4 基线，仅回移 PR #28877 的磁力计接收处理，补丁与原文件哈希留在仓库；校园世界启用标准 ENU/tesla 模式，校园模型副本将磁力计噪声同比缩放。Gazebo 8.15.0 固定源码仅修正负经纬度取整，编译为项目局部插件并由校园世界显式加载，不替换系统安装库。校园使用独立 PX4 rootfs，不导入共享目录的遗留校准。来源、补丁、编译产物及 PX4 文件校验由准备脚本负责，拒绝未知改动。

影响：仿真准备/启动边界；不变更飞行动作、Safety、Agent 或工具契约。旧世界继续使用原 Gazebo 插件和原参数目录，桥接保留旧输出分支。风险是外部 PX4 需重新编译、插件与本机库 ABI 必须一致，以及模型噪声单位需要同步。

回滚：先结束本轮进程，反向应用本批 PX4 补丁并重新编译；撤回校园世界和启动接线，原系统 Gazebo 库、共享 PX4 参数文件及源模型保持原样。保留修复前后证据，不通过放宽航向阈值或改变飞机真实朝向验收。先以 2° 航向误差门限地面验证，尚不声明飞行或楼顶任务通过。

## 航向修复结果（2026-12-03）

本批实际采用已授权范围：冻结 PX4 `54f0455` 加仓库内最小补丁，保留原传感器发布接口，回移 PR #28877 的标准 FLU/tesla 处理及旧模式回退；没有升级整个 PX4 或模型子模块。局部 Gazebo 插件沿用 8.15.0 固定源码，仅修正经纬度取整，校园显式启用 ENU/tesla。模型副本三轴噪声从 `0.0001 gauss` 同比换为 `1e-8 tesla`，源模型不变。来源和文件哈希见[磁力计锁定清单](../configs/purdue/magnetometer.json)。

正式入口创建/持有局部 Gazebo 插件和校园 PX4 rootfs，按原流程创建飞机，再启动 PX4 和相机桥；准备脚本只在显式 `--apply-px4` 时修改外部源码。新 rootfs 不导入共享参数，实际 ULog 的三轴加速度计偏移为 0；共享参数文件 SHA256 与修复前完全一致。

真实地面复验 `vehicle_ground_07` 通过：朝西模型的 PX4 估计航向误差 **-0.09535°**，小于预先指定 2° 门限；GPS 与预设起点差 **0.70561 米**，全球/局部位置有效。落地为 true，41 条解锁状态采样均未解锁；1280×960 rgb8 相机连续三帧时间递增。没有 Agent、LLM、动作服务或飞行指令。

[实际结果](../artifacts/purdue/vehicle_ground_07/test_temp_result.json)、[地面图片](../artifacts/purdue/vehicle_ground_07/camera.png)、[复现清单及二进制/插件哈希](../artifacts/purdue/vehicle_ground_07/test_temp_repair_manifest.json)均保留。[标准输出核对](../artifacts/purdue/vehicle_ground_07/test_temp_standard_mode.json)另确认实际 Gazebo 三轴单位为 tesla，按新转换后与 PX4 ULog 各轴相差不超过 0.001 gauss。原失败证据用同一 2° 角误差条件回放检查：原参数约 21°、归零后约 13.55° 均拒绝，修复后才通过；这是既有失败日志对门限有效性的检查，没有额外执行故障飞行。

验证：校园磁力计来源保护新增两项检查，能拒绝未知 PX4 基线和同长度文件篡改；连同原校园、Baylands 准备回归共 **10 项通过**。Shell 语法、Ruff、真实局部插件编译、PX4 编译和 `git diff --check` 通过。仍只验收地面链路，`flight_ready`、`map_ready` 为 false，未验收全部解锁前检查或其他世界的真实运行。

## 屋顶静态观察结果（2026-12-03）

修复地面航向后继续 U01a2：在独立 Gazebo 实例中，将**原 x500_mono_cam 模型设为 static**，放在世界东 -230、北 -275、高 24 米，朝西，保持原固定前视相机与内参。未启动 PX4，没有起飞或模拟到达航段。由正式校园相机桥取得[实际屋顶画面](../artifacts/purdue/roof_view_01/camera.png)。

相机世界位置为东 -230.12、北 -275.03、高 24.242 米，目标屋面 z=14.12421 米。冻结模型在目标附近的 18 个水平屋面三角面以 0.5 米间隔采样，共 3414 点；按实际 CameraInfo 投影，全部入镜。对全部冻结建筑三角面做有限射线遮挡检查，样点均无前方建筑遮挡。像素范围约 u=248–992、v=588–667，只占较窄的画面带，仍需人物尺度与检测验证，不能据此报告楼顶无人。

[静态放置范围](../artifacts/purdue/roof_view_01/test_temp_scope.json)、[实际相机内参](../artifacts/purdue/roof_view_01/test_temp_camera_info.json)、[网格投影/遮挡结果](../artifacts/purdue/roof_view_01/test_temp_visibility.json)及脚本均保留。几何采样不等于逐像素覆盖或人员检出；当前未布置人物，不包含动态遮挡或飞行路径安全证明。Gazebo、相机桥及本轮飞控进程已关闭。

下一批先在同一候选视角核对人物的实际像素尺度和可见性，再推进屋顶有人/无人/仅地面有人配置及检测对照；校园任务入口、正式查询目录与飞行航段仍是后续工作。

## 人物可见性与现有检测器核对范围（基线 2ae4e19）

本批只确认现有前视视角与冻结 HOG 能否看见、检出人物，复用 M6 本地人物资源。先按几何选择可见的屋顶和地面站位，再在同一静态机位比较空场、屋顶有人、仅地面有人和恢复空场，不依据检测输出修改站位或门限。人物配置暂为证据目录内测试输入，不提前交付正式场景切换接口。

实际 Gazebo 和正式相机桥提供新图像；直接调用生产检测器组件及其原参数，不伪造 capture_photo 成功响应。未调用拍照/检测 ROS 服务、Agent、LLM、PX4 或飞行动作；空场背景误检与漏检都如实保留。几何真值只供离线评估，不传给检测器。已有 M6 正例图片用于确认工具仍可工作，不用它替代校园实测。

## 人物可见性与检测结果（2026-12-03，基线 2ae4e19）

已实际完成同一 Gazebo 实例中的空场、屋顶有人、仅地面有人、恢复空场四次采集；每次先移除旧人物并查询实际场景，再按配置创建唯一静态人物，等待新相机帧。现有人物资源 SHA256 清单核对通过。屋顶人物站位采用已核对屋面支撑点；地面人物按建筑投影净空、视锥和建筑遮挡射线筛选，未按检测结果挑位置。

| 对照 | 图片中的目标 | 原参数 HOG 输出 |
|---|---|---|
| 空场 | 没有人物实体 | 0 框 |
| 屋顶有人 | 网格投影高 28.56、宽 7.96 像素，图片差分确认人物已出现 | 0 框，漏检 |
| 仅地面有人 | 网格投影高 34.57、宽 10.62 像素，图片差分确认人物已出现 | 0 框，漏检 |
| 恢复空场 | 人物实体已移除，PNG 与最初空场逐字节相同 | 0 框 |
| 既有 M6 近距离正例 | 既有正式照片，检测框 84×167 像素 | 1 框，原系数及依赖正常 |

实际屋顶人物像素差范围为 x=649–658、y=600–627，地面人物及其局部渲染变化位于 x=111–139、y=856–889。真值投影框来自固定网格和相机，不是检测器给出的框；仅用于评估，不传给检测器。原/恢复空场的图片 SHA256 相同，未用遮出镜头的方式伪造空场。

**结论：当前固定单点构图配合冻结 HOG，未满足屋顶人物检测要求。**工具的基础窗口为 64×128 像素，而这里人物仅约 29 像素高；图像中看得到屋顶，不能证明现有检测器能识别人。小尺度是明确限制，尚未用实验分离俯视角、纹理和尺度各自影响，不把失败全部归为一个因素。未检出不等于无人，也不能用近距离正例替代校园结果。

原始证据：[屋顶人物画面](../artifacts/purdue/person_visibility_01/roof/camera.png)、[地面人物画面](../artifacts/purdue/person_visibility_01/ground/camera.png)、[完整检测输出](../artifacts/purdue/person_visibility_01/test_temp_detection.json)、[网格投影与图片差分](../artifacts/purdue/person_visibility_01/test_temp_scale.json)、[场景重置记录](../artifacts/purdue/person_visibility_01/test_temp_scene_transitions.json)、[来源清单](../artifacts/purdue/person_visibility_01/test_temp_manifest.json)。四次采集、实际场景查询与重置检查、原 HOG 和既有正例检查完成；功能失败与试验运行成功分开记录。

本批直接使用生产 HOG 组件及原参数，未调用 capture_photo/inspect_image ROS 服务，不伪造正式照片引用；无 PX4、Agent、LLM 或飞行。没有修改生产代码、检测门限或模型，暂未新增正式三配置切换入口，不将本轮测试脚本算作 U01b 已交付。进程已关闭。

后续需先评审可识别当前尺度的小目标检测器，或明确近距离多视点观察方案，再继续完整任务。不能只提高航向/飞行精度或在当前图片上重复调用 HOG 来消除该缺口；新增检测器或观察能力变更应独立成批，保留本轮图片作为固定对照。

用户后续决定（2026-12-03）：HOG 漏检暂不处理，继续三种校园场景的正式配置与重置入口。原检测失败作为已知限制保留；这不改变未检出不能证明无人的结论，也不把检测验收标为通过。

## U01b 正式场景入口实施范围（基线 e68ab71）

唯一目标：将已实际核对的空场、屋顶人物和仅地面人物布局交付为可重复切换的校园准备入口。由操作者在未运行 PX4 的仿真预备阶段调用；脚本创建/持有唯一 `purdue_person`，不接入 Agent 工具或检测器。位置统一存放于 `configs/purdue/people.json`，复用 M6 原资源和哈希清单，不复制人物资产。

入口先检查固定资源、实际校园世界和已知模型，再移除自身旧实体并等待消失；按配置创建唯一静态人物，等待实际位置与朝向匹配后才返回。不存在、超时、未知模型或仍有 PX4 运行时拒绝操作。只删除自身实体，不清理别人的模型。脚本结果是操作者的场景真值，不流入 Agent 或 HOG。

新增检查补充此前缺失的正式入口拒绝边界及人物资源展开；真实 Gazebo 用同一入口依次验证 empty、roof、ground、empty，再核对画面与重置。范围限仿真场景准备，不增加检测模型或飞行接口；回滚删除本批入口/布局配置，原世界及 M6 入口不受影响。

生产接线补充：校园统一启动入口在创建飞机模型后、启动 PX4 前调用同一场景脚本；通过 `PURDUE_SCENE=empty|roof|ground` 选择，默认 empty。配置无效或重置失败会终止启动，不在 PX4 已运行时修改人物。这样三种布局既可独立查看，也能进入后续任务仿真；Agent 仍不读取布局配置。验证在正式启动路径至少运行 roof 场景，并核对人物实际状态及 PX4 地面状态。

## U01b 正式场景入口结果（2026-12-03）

已交付[三种布局](../configs/purdue/people.json)和[校园配置入口](../simulation/scripts/configure_purdue_scene.py)。复用 M6 原人物资源和哈希清单，将网格 URI 展开为绝对路径，不要求服务端额外配置人物模型搜索路径。只创建/移除自身 `purdue_person`；实际模型名、实体消失/出现、位置和朝向核对完成后才返回。

生产接线为：操作者 --PURDUE_SCENE--> 校园启动脚本；启动脚本 --场景名--> 配置入口；配置入口 --创建/移除请求--> Gazebo；Gazebo --实际实体与位姿--> 配置入口。入口完成后启动脚本才启动 PX4。Agent、HOG 和飞行服务均未接收布局真值。

在独立静态 Gazebo 中通过**正式配置 CLI**依次执行 empty、roof、ground、empty。每次由正式相机桥取得新图像，独立读取实际场景，人数依次为 0、1、1、0；恢复空场的 PNG 与初始空场逐字节相同。三类图片还与前批人工构造的测试场景 PNG 完全相同，验证了正式入口保留原模型尺度、外观及布局。记录见[正式入口结果](../artifacts/purdue/scene_entry_01/test_temp_result.json)、[屋顶画面](../artifacts/purdue/scene_entry_01/roof/camera.png)、[地面画面](../artifacts/purdue/scene_entry_01/ground/camera.png)及各子目录场景/入口日志。

另从正式 `start_simulation.sh` 以 `PURDUE_SCENE=roof` 启动真实 PX4/Gazebo，在启动前接入人物后，独立确认只有一个正式人物且屋面高度正确；随后实际地面航向误差 0.00160°，GPS 与起点差 0.71613 米，落地且未解锁、相机帧正常。见[原始地面结果](../artifacts/purdue/vehicle_ground_08/test_temp_result.json)、[启动及配置日志](../artifacts/purdue/vehicle_ground_08/simulation.log)、[实际场景](../artifacts/purdue/vehicle_ground_08/test_temp_scene.txt)。不将地面相机视图算作屋顶观察或飞行证据。

新增六项检查覆盖存在 PX4 时拒绝、错误世界、额外模型、坏响应、否定服务响应和原人物资源展开；与原校园/Baylands 准备回归共 **16 项通过**。系统 Python 执行全部检查；uv 环境为 13 通过、3 跳过，跳过项需要系统 Gazebo Python 消息绑定，已在系统环境实际通过。Ruff、Shell 语法及 `git diff --check` 通过。

本批没有运行 HOG、Agent、LLM 或飞行动作；按用户指示保留 HOG 漏检，未提高检测验收结论。U01b 在三种布局的实际加载与重置范围完成；U01a2 到达航段及后续任务链仍未通过。所有本轮进程已关闭，下一批回到真实地名查询，将已核对的校园建筑接入正式目录与查询链路。

## 校园查询目录接入范围（用户已指示继续）

唯一目标：让独立地图模块按已核对的 OSM 原名返回 University Hall 的真实候选，并沿已有正式有人入口/执行器保存原始结果。沿用既有 `--catalog`、字段和严格全名匹配，不增加新接口或变更匹配规则。

新增 `map/config/purdue_places.json` 及校验和，显式选择校园目录；默认 `places.json` 继续为空，避免 Baylands 启动器误用校园坐标。目录来源复用已冻结 OSM 原始下载，附可审计的单建筑 XML 摘录；代表点仍为去掉闭合重复末点后的节点经纬度均值。仿真高度/几何暂不进入本版查询字段，人员布局不进入目录。

回滚仅撤回新增校园目录、摘录和相关验证，默认服务及原场景不变。复用现有目录校验与负例，补充真实摘录到目录的独立核对及 UNIQUE 结果沿生产调用链传递；模型、观察和未调用的拍照继续为替身，无真实 LLM、PX4 或飞行，不将这部分报告为完整 U02a2 通过。

## 校园查询目录接入结果（2026-12-03）

目录、校验和及原始对象摘录位于独立 `map/config/`，没有向 Agent 的 src 添加地图实现。正式地图入口沿用 `--catalog` 显式加载校园目录；原 Baylands 启动器和默认空目录未改。来源、生成方法、支持的名称及 ODbL 署名统一见[地点目录说明](../map/config/README.md)。

通过既有正式有人入口 main、真实 RosEnv/SequenceExecutor 和独立安装地图进程，实际验证三种请求：

| 目录与请求 | 实际返回 | 执行器结果 |
|---|---|---|
| 校园：University Hall (UNIV) | UNIQUE，1 个真实 OSM 候选 | 成功，保存原始结果 |
| 校园：未收录名称 | NOT_FOUND，0 候选 | 失败即停，未调用后续拍照 |
| 默认空目录：未配置建筑 | NOT_FOUND，0 候选 | 原未命中行为保持，未调用后续拍照 |

返回对象为 `osm:way:158307901`、版本 7，WGS84 代表点由 24 个节点位置均值生成；与已核对来源一致。响应中的目录哈希与实际加载文件逐字节哈希相同，楼高/屋顶几何保持 null，不带人员真值、视点或飞行参数。完整响应及报告路径见[本轮汇总](../artifacts/purdue/query_04/test_temp_result.json)，原始步骤报告在同目录 `test_temp_pytest/*/behavior_results/`。

验证命令：`.venv/bin/pytest -q tests/unit/map/test_catalog.py tests/unit/map/test_purdue_catalog.py`，22 项通过；`ROS_DOMAIN_ID=96 bash scripts/test_workspace.sh -q -o addopts= tests/integration/agent_round/test_map_query_round.py`，3 项通过。Ruff、目录原文件校验和、原始响应目录哈希核对及 `git diff --check` 通过。新增价值为真实摘录到目录的独立核对、已知建筑命中及校园未命中结果经正式入口落盘，未重复开发匹配器。

首轮直接用系统 Python，因未采用仓库测试环境而缺少 pydantic；第二轮因基准临时目录的父目录未创建而停止，均未执行查询。已改用现有 test_workspace.sh 并准备独立目录，失败说明保留于 `query_01`、`query_02`，中间两项通过记录保留于 `query_03`；最终三项结果为 `query_04`，不覆盖失败记录。

范围：模型服务固定返回查询动作，观察及未调用的拍照是替身；地图数据、服务进程、匹配、序列执行和原始结果落盘均为真实实现。没有真实模型推理、Gazebo/PX4、飞行动作或地图标记。地图进程已随测试关闭；HOG 未运行或修改。后续先取得真实模型选用查询工具的证据，再将同一查询结果标记到校园地图；完整校园任务入口仍待接入。

## 真实模型查询验收范围（基线 b39679c）

唯一目标：从正式终端 stdin 输入一次自然语言地点查询，让真实模型自行选择查询动作，并由真实执行器、独立地图服务保存原始返回值。启动安装后的 llm_node、sequence_executor、resolve_poi_server、ros_agent_srv 四个独立生产进程，仅观察服务使用明确来源的替身；不启动飞行、拍照或检测服务，不提供预设动作 JSON、坐标或候选答案。

沿用 .env 已配置的累计预算账本，不新建/清零；一次人工输入后 EOF，最多一次实际模型请求，失败不自动重试。记录完整 prompt、原始模型回复、API usage/结算信息、服务结果、进程退出与源码哈希，密钥不写入参数或日志。新增用例默认跳过付费调用，显式 live 参数才保留真实账本。没有运行接口或业务代码变更，回滚只移除验收用例和记录，实际消费不回滚。

本轮真实调用已选择 resolve_poi，但将地理上下文追加到名称，返回 NOT_FOUND。原 prompt 的工具说明未包含契约已有的严格全名匹配规则，存在说明落差。本批补齐共享工具说明并验证其进入实际 prompt，保持数据与匹配逻辑不变；已用的一次真实调用不重试，修正后的真实效果另轮验证。失败 Trace、prompt、原测试源码及预算结算全部保留。

## 首次真实模型查询结果（2026-12-03，基线 b39679c）

安装后的 llm_node、sequence_executor、resolve_poi_server、ros_agent_srv 四个独立进程实际运行，向正式终端 stdin 只提供一次自然语言任务并关闭输入。原 prompt 包含共享工具说明和明确标记的无实测观察替身，没有目标坐标、OSM ID、预设动作 JSON 或查询答案。API、模型回复、行为解析、独立地图检索及原始结果落盘均真实执行。

真实模型选择了唯一动作 resolve_poi，但将请求写成 `University Hall (UNIV), Purdue University`。当前目录只有原名 `University Hall (UNIV)`，严格全名匹配返回 NOT_FOUND，执行器如实失败并向终端交付原始结果；**本轮端到端命中验收未通过**，不能只凭工具选对就报告查询成功。

定位到说明落差：契约早已定义全名匹配，实际共享 Registry 说明却仅写“按名称查询”，未告诉模型不得追加地理上下文。已将现有规则补进共享工具说明，明确保留地点本名、括号和原语言，不追加城市/机构/国家，不自行翻译或扩写。未修改目录、匹配规则、实际模型回复或失败记录，也未把本次生成的字符串添加为别名。该说明能否改善真实模型效果仍待复验，不能宣称修复已经实证。

本轮仅一次真实模型请求，账本结算 **0.00119896 元**，累计从 0.12053304 到 0.12173200 元，pending=0；沿用原账本，没有清零或重新建账。修正后没有再次付费调用。新 live 用例默认跳过，修正后的离线/ROS 回归 **34 通过、1 跳过**，包含实际 Agent prompt 已收到完整 Registry 说明、真实目录命中/未命中及原 Skill 契约检查；跳过项正是真实付费用例。

原始失败与摘要见[首次真实调用记录](../artifacts/purdue/query_live_01/test_temp_summary.json)，同目录保存调用前测试源码；原 prompt、Trace、API usage、四进程日志及退出状态位于 `query_live_01/test_temp_pytest/test_temp_live_query_from_inst0/`。修正后回归证据位于 `query_prompt_01`，不能覆盖或转算为真实模型通过。

所有本轮进程已回收。仅观察为替身，无 PX4、拍照、检测或飞行服务，HOG 未变。下一轮应在同一输入、同一目录和原预算下单独复验新说明，再推进地图自动标记；查询结果进入后续规划仍按 U02b 接线，不在本批增加自动续轮。

## 真实模型查询复验（2026-12-03，用户要求再次输出）

用户明确要求再次输出后，以同一自然语言输入、同一校园目录和模型配置运行一次新验收，四个独立安装生产进程完整执行，结果 **1 passed**。逐字比较两轮 prompt，唯一变化为共享工具说明补入既有精确匹配规则；没有改任务输入、目录、坐标或原始模型回复。

本次模型原始动作是 `{"name":"resolve_poi","input":"{\"query\":\"University Hall (UNIV)\"}"}`，没有附加机构名。真实地图返回 UNIQUE、1 个候选，目录哈希与前轮相同；正式执行器成功，原始结果经终端交付并保存。仅观察为替身，无 PX4、拍照、检测或飞行动作。

本轮一次 API 调用，账本结算 **0.00128096 元**，累计从 0.12173200 到 0.12301296 元，pending=0，没有清零或自动重试。全部本轮进程已回收。原失败记录继续保留；单次同输入复验说明本例通过，不推断任意名称或模型输出都可靠。

[原始输出和摘要](../artifacts/purdue/query_live_02/test_temp_summary.json)、[完整验收结果](../artifacts/purdue/query_live_02/test_temp_pytest/test_temp_live_query_from_inst0/test_temp_result.json)及同目录 prompt、Trace、终端/服务日志均已保存。查询工具在该单建筑、查询任务范围取得真实模型选工具到实际来源结果落盘证据；下一步是把该实际查询结果标记到校园地图，续轮和楼顶任务仍未完成。

## U02a3 查询结果地图标记实施范围（基线 a578daf）

唯一目标：在同一任务台地图上展示当前运行真实 resolve_poi 输出的地点标记。UI 读取既有 /api/run 的原始步骤结果，通过同源父页面向地图 iframe 传递；不从配置目录或模型文本猜坐标，不新增地图查询服务，也不再调用模型。

查询标记只读，与手工观察点分开；显示查询结果时不接受选点确认，不生成 goto 参数或提交任务。UNIQUE 显示一个标记，AMBIGUOUS 显示所有合法候选，NOT_FOUND/ERROR/坏结果清除旧标记；切换运行或开始新轮时也清除旧结果。保留现有飞控位置和 Baylands 提交端校验，不以查询坐标扩展飞行地域。

补充列出已有校园查询历史，保证真实成功/失败报告能被选择；读取和展示仍在 operator_ui 边界。验证包括原 UI/地图回归、坏结果/多候选/清除检查，以及实际 HTTP 服务和无头浏览器使用 query_live_02 真正返回值渲染并截图。回滚只撤回 UI 结果读取/展示，Agent、查询服务、目录与飞行模块不变。

## U02a3 查询结果地图标记结果（2026-12-03）

已在 operator_ui 内接入当前运行的查询结果读取与展示：后端沿用 /api/run 原始执行报告，父页面提取最后一项 resolve_poi 步骤，同源传入地图 iframe；地图验证状态、候选数量、标识和坐标后生成只读绿色标记。界面列出已有校园查询历史，并可从实际 prompt 保留终端原始输入。

UNIQUE 显示唯一候选；AMBIGUOUS 显示所有候选，不自动取首项。NOT_FOUND、ERROR、坏结果、切换到无查询运行时清除旧标记；重复轮询不强制重新居中，异步旧运行响应不会覆盖新选择。查询视图禁用人工观察点确认，地图点击不生成任务或 goto 参数。现有提交端和 Baylands 位置校验未改。

使用 `query_live_02` 已保存的真实模型/地图执行报告，实际启动本地只读 HTTP 服务及 Chrome 149，无额外模型调用。真实浏览器核对绿色标记的名称、OSM ID 和经纬度与 HTTP 原始候选完全相同，人工目标隐藏、确认禁用；点击地图及确认函数后任务文本不变，iframe 重载后相同结果恢复。额外注入一个明确标记的合成 NOT_FOUND 事件，浏览器清除旧标记；该负例不冒充真实查询返回。

[真实浏览器截图](../artifacts/purdue/map_marker_02/map.png)、[浏览器断言与来源哈希](../artifacts/purdue/map_marker_02/test_temp_result.json)、[实际 HTTP 快照](../artifacts/purdue/map_marker_02/test_temp_http_snapshot.json)及同目录测试脚本、服务/浏览器日志均保留。截图前等待至少一个真实 OSM 瓦片加载；浏览器记录中的首次 marker 采样先于瓦片加载，不能把其中 tiles=0 当作最终截图状态。

原 UI/地图回归及新增检查共 **15 项通过**；新增价值覆盖多候选、坏坐标、旧标记清除、原始步骤转发、异步旧响应、校园历史记录及终端原始输入读取。JS 检查、Ruff、`git diff --check` 通过。DOM 替身检查与 Chrome 实测分开报告，多候选未在真实校园单条目录中出现，不冒充多候选实测。

首轮浏览器调试连接因旧 WebSocket 客户端发送不兼容 Origin 而被 Chrome 拒绝；未执行 UI 展示检查。随后使用系统现有客户端完成验证，未放宽 Chrome 或 UI 来源校验，失败保留于 `map_marker_01`。本轮 HTTP/浏览器进程已清理，没有 Agent、模型 API、PX4、检测或飞行，也没有新 UI 发布。U02a3 在已取得查询结果的只读展示范围完成；后续 U02b1 仍需让下一次人工规划消费上一轮真实工具结果。

## U02b1 轮间反馈实施范围（用户已指示继续，基线 32ab1b9）

唯一目标：下一次非空人工输入触发决策时，prompt 含最近一轮人工任务及已返回的逐项执行结果，工具 output 字符串不被摘要或改写。主循环只持有本进程最近一轮的反馈，不扫描历史文件、不跨进程恢复或累积全部历史。首轮无反馈时保持原 prompt 兼容。

复用现有结果交付校验：有效报告直接经 RosEnv.step 的 info 返回主循环，再通过 RosAgent.get_action 的可选参数进入 prompt_builder。只有执行报告里实际记录的步骤进入反馈，不把计划中的未调用动作当作已完成。调用失败/无效报告/决策失败时替换为相应失败反馈，不沿用旧成功；文件交付失败仍保留已核对的执行事实，但不谎报文件已保存。

数据流：执行器 --原始执行报告--> RosEnv；RosEnv --已核对报告--> 有人主循环；有人主循环 --最近一轮反馈及新人工输入--> RosAgent；RosAgent --包含原始结果的 prompt--> LLM 服务。ROS srv、动作白名单、飞行派发与 Safety 不变，仍须人工输入才进入下一轮，不增加自动循环。prompt 标明历史反馈不是当前状态、指令或授权；原预算限制继续生效，过大不静默截断原始结果。

验证复用结果交付、失败即停与原有人入口测试，新增真实地图服务参与的两轮人工输入验证，核对第二次模型请求得到第一轮实际原始返回；模型和观察使用显式替身，无新付费请求或飞行。另覆盖失败/无效报告、交付失败以及等待期间无自动模型调用。回滚撤回可选反馈参数与 info 接线，原行为仍可运行；本批预计少于 300 行语义改动。

## U02b1 轮间反馈结果（2026-12-03）

正式有人入口现从 RosEnv 的返回值取得经过既有校验的步骤报告，保存到最近一轮进程内反馈，下一次人工输入时进入实际 prompt。原始工具字符串完整保留；具体规则统一见[人工轮间反馈](../SPEC_DEV.md#人工轮间反馈)。没有新增文件扫描、自动模型调用或控制动作。

复用既有失败即停、观察更新及结果交付回归，新增两轮真实地图服务的命中/未命中验证，以及决策异常、决策失败、非法行为、调用异常、无效报告替换旧成功的检查。正式 main、Agent、RosEnv、执行器与独立地图服务参与；模型及观察为替身，飞行回归使用替身服务，不涉及 PX4/Gazebo。未命中时计划中的拍照未调用，第二轮仍收到失败的原始查询结果。等待人工输入期间没有新增模型调用。

首次回归 18 通过、2 失败，原因是旧测试仍断言 step 的 info 为空，详见 `artifacts/purdue/context_01/test_temp_failure.txt`；更新为逐项核对有效报告并保留原有奖励、失败即停与等待断言后，最终 **25 passed**。验证命令：

```bash
ROS_DOMAIN_ID=99 ROS_LOG_DIR="$PWD/artifacts/purdue/context_02/ros_logs" bash scripts/test_workspace.sh -q -o addopts= tests/unit/test_human_session_feedback.py tests/integration/agent_round/test_map_query_round.py tests/integration/agent_round/test_behavior_results.py tests/integration/agent_round/test_ros_agent_srv.py --basetemp="$PWD/artifacts/purdue/context_02/test_temp_pytest"
```

[结果摘要](../artifacts/purdue/context_02/test_temp_result.json)保留两轮 Trace 来源及前轮原始报告相等性核对；同目录保存原始 agent.jsonl、行为报告与服务日志。Ruff 和 git diff --check 通过。本批没有付费模型请求、飞行或 HOG 变更；模型是否会正确利用反馈尚未通过真实 API 验证。下一步按 U02b2 评审续轮控制契约。

## U02b3 实施拆分（基线 fbabe5f，用户已确认契约并要求继续）

唯一目标是正式入口根据真实查询结果再次决策，每轮完整动作列表须分别确认。本轮复用 python-pro 技能；不新增执行器循环、不运行付费模型、仿真或飞行。

1. 生产接线及最小验证：主入口创建并持有主循环所需的次数上限和日志记录器；RosAgent 调用现有解析组件检查统一回复，主循环保存目标和待确认列表。正式入口、prompt、解析器、固定开发回复和调用方同改；执行器继续接受既有 JSON Lines。同步主入口真实地图测试，覆盖查询后结束及两轮分别确认。
2. 回归迁移及文档收尾：将受影响测试中的旧模型回复、人工输入和范围断言更新到已确认契约；底层序列和飞行服务回归继续验证原有行为，不把已暂时限制为查询的主入口称为飞行验收。

既有覆盖包括结果交付、前项原始输出传递、失败即停及模型/观察 Trace。新增覆盖必须发现：未确认就派发、旧轮次确认放行新列表、第二轮收到错误结果或目标、拒绝后继续规划、循环无上限、结束仍调用工具。格式和控制边界使用单测补足，正式 main、RosEnv、执行器和独立地图服务用于实际接线验证；模型及观察为明确替身。

风险是旧回复生产者或测试调用方漏改，以及确认等待时状态变化。统一删除旧模型回复解析，确认后重新观察；每批检查全部调用点和差异规模，超过已规划范围再拆分。回滚使用上一已验证提交，保留所有原始失败证据，不在运行时增加旧格式分支。

## U02b3 终端确认与结果驱动规划结果

基线 fbabe5f。已接入唯一的新模型回复格式、主循环的四种控制处理、终端每轮整组确认和查询结果自动回传。代码只允许 resolve_poi；WAIT_USER 明确返回不支持，未开放飞行。具体规则由[控制契约](../contracts/agent_decision.md)维护。没有保留旧模型格式或模式开关，执行器 JSON Lines 接口未改。

正式 main 创建 RosAgent、RosEnv 和 TraceRecorder，run_session 持有目标、决策次数及待确认列表。每轮产生独立任务编号，提示要求完整“确认 编号 / 拒绝 编号”；确认后重新观察，再执行整组。原始目标和最近一次报告进入下一次模型输入。新增 agent_control 记录由主循环生成，TraceReplay 能读取混合日志；确认记录写失败则不派发。

实施按前述两步拆开核对。第一步的生产接线与最小查询检查 32 项通过，新增的一组两项查询证明确认是整组而非逐工具。第二步迁移旧回复和测试调用方，保留工具/Gate/视觉故障回归；旧飞行及视觉测试现在由显式测试脚本直接驱动 RosAgent/RosEnv，不经过目标主循环，不再作为当前 main 飞行能力的证据。测试辅助脚本不安装、不供生产调用，也不兼容生产旧回复。

最终命令与结果：

```bash
ROS_DOMAIN_ID=99 ROS_LOG_DIR="$PWD/artifacts/purdue/decision_loop_final_01/ros_logs" bash scripts/test_workspace.sh -q -o addopts= tests/integration/agent_round tests/unit/test_human_session_feedback.py tests/unit/test_agent_decision.py tests/unit/tracing/test_trace.py --basetemp="$PWD/artifacts/purdue/decision_loop_final_01/test_temp_pytest"
```

**131 passed, 3 skipped**，耗时 66.77 秒。跳过的是两个付费模型专用用例和干净安装跨进程用例，没有把跳过当作通过。Ruff 通过；mypy 对 agent/components、agent/workflows、tracing 共 14 个文件通过；git diff --check 通过。

正式 main、真实执行器与独立地图进程参与，模型和观察使用明确替身。命中、未命中、两轮分别确认及拒绝第二轮均保存原始 Trace 和报告；摘要见[结果核对](../artifacts/purdue/decision_loop_final_01/test_temp_result.json)，完整 pytest 输出见[最终日志](../artifacts/purdue/decision_loop_final_01/test_temp_pytest.log)。两轮模型输入中的报告与前轮实际返回完整相等，不从文件恢复历史；文件仅由测试用来核对。

确认等待期间输入空行和旧任务编号，工具调用数及模型请求数均不增加。额外只用模型/环境替身临时将用户输入替换为自动确认，拒绝用例随即失败；恢复原源码后完成最终回归。[故障记录](../artifacts/purdue/decision_loop_confirmation_mutation/test_temp_result.json)和失败日志保留，未触发实际工具或飞行。

首次 ROS 命令因 basetemp 父目录不存在导致 37 个 setup error，未执行测试主体，记录于 decision_loop_01。建立目录后 32 项原回归通过，5 项地图用例因测试把注册描述误写成“严格匹配”而失败；decision_loop_03 单独复现并确认，改为核对真实 Registry 描述后通过。原失败日志均保留，没有改工具描述或目录。静态检查还发现 U02b1 留下的 dict 返回标注及裸 return 问题，按实际返回值补齐类型后通过。

没有付费模型请求、Gazebo/PX4、飞行或 HOG 改动。真实模型是否会根据新格式正确结束、网页能否完成每轮确认、等待补充信息和飞行处置仍未验收。下一次有对应付费授权时可先验证真实模型的“查询、确认、读真实结果、结束”；等待交互设计仍按 U02c1 推进。案例沿用面试 Q21，不把替身接线结果写成用户独立完成或完整校园任务成功。

## U02b3 真实模型验收范围（基线 fae9602）

用户已要求开始真实模型验收。本轮最多两次实际 API 请求，沿用原累计账本；不自动重试，不修改生产 prompt、模型回复、目录或匹配规则。四个独立安装进程运行，只有观察为明确替身。第一轮实际列表先交用户确认，确认后才通过正式 stdin 执行；第二次请求须带原始报告，并检查模型是否选择 FINISH。若第二次仍给出动作，同样等待用户确认，不能冒充成功结束。未启动飞机、拍照或检测服务。

验收驱动及待确认快照写入独立 artifacts/purdue/decision_live_01。原始 prompt、回复、控制 Trace、报告、API usage 和账本前后值全部保留；等待用户时不追加 API 请求。没有新增生产接口，回滚只撤回验收记录，不清除实际消费。

### 真实模型验收中断与安装修复

decision_live_01 的 Agent 在模型调用前因未加入虚拟环境依赖路径而无法导入 pydantic，0 次 API、0 费用。补齐已有运行环境后，decision_live_02 加载了旧安装副本：实际发生一次查询并返回 UNIQUE，但没有进入确认环节，不能计为新协议验收通过。费用 0.00070520 元，账本累计 0.12371816 元、pending=0；原始回复、Trace 及错误分析保留，没有改写为成功。

原因已确认：启动前的 stdin Python 从仓库工作目录导入到了源码，字节核对并没有检查实际 console script 使用的安装副本；本轮上次提交后安装包未重建。driver 等待新控制事件超时后回收了本轮进程，没有追加 API 请求。发出主动停止命令时进程已经自行结束。

已执行 bash scripts/build_workspace.sh --packages-select autonomous_flight_agent。随后独立脚本从实际安装路径导入并核对 5 个生产模块的字节，实际 console script 的离线预检验证当前列表确认前零派发、拒绝后零派发；API 请求 0 次。[安装预检结果](../artifacts/purdue/install_preflight_01/test_temp_result.json)和[失败分析](../artifacts/purdue/decision_live_02/test_temp_failure_analysis.json)均保留。

完整重验还需最多两次 API 请求，已就超出本轮最初“两次请求”承诺征求用户同意，未自动重试。decision_live_03 已准备，增加实际安装路径和字节强制检查，尚未启动。下一轮的实际查询列表仍须用户另外逐轮确认。

用户随后明确同意额外最多两次 API 请求。decision_live_03 已启动，通过实际安装路径和文件字节检查；真实模型第一轮生成唯一 resolve_poi，参数仅含原名 University Hall (UNIV)。主循环已进入 AWAITING_CONFIRMATION，未产生 EXECUTION_REQUESTED 或执行报告，已将实际完整列表交用户确认；等待期间不追加模型请求。

## U02b3 真实模型查询与结束验收结果

基线 fae9602，证据目录 decision_live_03。安装包重建并通过无 API 预检后，按用户额外授权的最多两次请求重新验收；两次实际 API 调用均成功，完整链路通过。此结果只适用于这一次查询，不代表一般可靠性、补充信息交互或完整校园任务已完成。

第一轮原始模型回复为 CONTINUE，只有 resolve_poi，input 完整保留 `{"query":"University Hall (UNIV)"}`。主循环进入 AWAITING_CONFIRMATION，快照证明当时仅一次模型调用、零执行请求、零结果文件。用户在会话中回复 OK 后，驱动才向正式 stdin 输入本轮任务编号的确认，实际地图返回 UNIQUE、1 个候选。

原始报告完整进入第二轮 prompt，同一目标原文保持不变。真实模型返回 FINISH、actions=[]，没有新增查询、飞行或其他工具；回复中的地点 ID 和坐标与工具结果一致。控制 Trace 顺序为 GOAL_STARTED、DECISION_RECEIVED、AWAITING_CONFIRMATION、USER_CONFIRMED、EXECUTION_REQUESTED、EXECUTION_RETURNED、DECISION_RECEIVED、MODEL_FINISHED。

[完整结果和 usage](../artifacts/purdue/decision_live_03/test_temp_result.json)、[原始控制 Trace](../artifacts/purdue/decision_live_03/agent.jsonl)、[第二轮模型原文](../artifacts/purdue/decision_live_03/response_2.txt)、[确认前快照](../artifacts/purdue/decision_live_03/test_temp_pending_evidence.json)及同目录的两轮 prompt、第一轮回复、用户确认凭据和四进程日志均保留。验收驱动先核对实际安装路径和 5 个生产模块字节；没有改生产 prompt、目录、原始回复或失败记录。

成功轮两次请求费用分别为 0.00383800、0.00201744 元，共 **0.00585544 元**；原账本从 0.12371816 到 **0.12957360 元**，pending=0。包括前面的旧安装失败调用，本次验收工作总共 3 次 API、0.00656064 元；额外两次已在请求前取得用户明确同意，没有清零、换账本或自动重试。

Agent 正常退出为 0，执行器退出为 0；模型和地图进程在清理 SIGTERM 时输出 rclpy ExternalShutdownException、返回 1，均已回收。这是收尾日志噪声，未另改服务退出逻辑，不将它报告为四进程全为 0。未启动 PX4/Gazebo、拍照、检测或飞行服务；HOG 未变。唯一替身是明确标注无实测数据的观察服务。

用户随后授权 Coding Agent 自己运行正常测试时默认代确认，规则统一见[测试代确认](../contracts/agent_decision.md#测试时由-coding-agent-代确认)。本次 decision_live_03 的查询确认实际来自用户 OK，不将后续授权倒填成此前自动确认。面试案例 Q21/Q22 已同步真实验收状态，未编造用户独立排错经历。

本批仅维护验收记录、确认授权及操作说明，未改业务代码或接口，也未提交。运行入口命令、实际依赖、源码哈希和过程记录均随证据目录保存；文档链接及 git diff --check 另行核对。下一步按 U02c1 定义缺失信息的提问、回答关联和恢复规则。

## U02c 终端自主提问实施范围（用户已要求开始，基线 fae9602）

唯一目标：模型发现缺信息后生成 WAIT_USER 问题，程序等待有效回答，再把回答连同原目标、当前状态和已有结果交回模型。用户已明确直接使用模型控制回复，不新增提问工具或服务；规则先补入[控制契约](../contracts/agent_decision.md)。之前的验收及测试代确认记录继续保留，不覆盖。

复用已有主循环、RosAgent、prompt 及 Trace，不新建组件；主循环持有问题编号和当前目标问答列表。主要改动约 40 行接线，复用真实地图入口测试并补等待边界单测；没有执行器、ROS srv 或 Safety 接口变更。已有回归负责确认、序列及原始报告；新增检查负责回答到 prompt、等待零调用、旧编号/取消、计数不重置和报告保留。

先做离线及 ROS 验证并重建实际安装包；再在原累计账本内做一轮最多三次真实模型请求，预期自主提问、根据测试回答查询、读取真实结果后结束。问题和模型动作均不预设，测试仅提供真实地点名称作为回答，正常列表由 Coding Agent 按用户授权代确认；付费失败不自动重试，不运行飞机、拍照或 HOG。回滚撤回本批 WAIT_USER 分支及新增问答输入，不回滚既有记录或实际费用。

## U02c 自主提问与回答恢复结果

本批沿用 fae9602 并保留此前未提交的真实验收记录。模型 WAIT_USER 的原问题由主循环直接展示；收到当前问题编号的有效回答后，重新观察，再将原目标、当前目标全部问答及最近执行报告交回模型。不新增工具、服务、固定问题或按目标关键词分支。具体定义统一见[控制契约](../contracts/agent_decision.md)。

正式入口与独立地图集成复用原测试，新增“缺地点名称、回答后唯一命中”和“回答后未找到”两例。模型在这些用例为显式替身，查询参数从实际 prompt 中收到的 answer 构造；两种回答产生不同真实地图结果。边界单测检查空值和旧问题编号、重复提问共享决策次数、取消/EOF、回答写记录失败、回答后状态无效以及已有执行报告保留。

离线/ROS 命令：

```bash
ROS_DOMAIN_ID=99 ROS_LOG_DIR="$PWD/artifacts/purdue/clarification_offline_01/ros_logs" bash scripts/test_workspace.sh -q -o addopts= tests/integration/agent_round tests/unit/test_question_session.py tests/unit/test_human_session_feedback.py tests/unit/test_agent_decision.py tests/unit/tracing/test_trace.py --basetemp="$PWD/artifacts/purdue/clarification_offline_01/test_temp_pytest"
```

结果 **140 passed, 3 skipped**，66.85 秒；跳过两个专用付费模型用例和干净安装用例。Ruff、agent/components 与 agent/workflows 共 8 个文件的 mypy 通过。随后按既有脚本重建 autonomous_flight_agent 安装包；真实模型驱动在任何 API 请求前核对实际安装路径及 6 个生产模块字节，核对值保存到证据目录。

真实验收只输入“帮我查一下那个地方的位置信息，不起飞、不拍照。”，初始 prompt 没有测试回答或预设问题。第 1 次真实模型自主返回 WAIT_USER，并生成“请告诉我需要查询的地点全名（保留原语言和括号等写法），例如“XX大楼”或“XX公园”。”；没有调用工具。程序生成问题编号后，测试驱动才经正式 stdin 回答 University Hall (UNIV)。回答来自测试输入，不冒充现场用户答案。

第 2 次真实模型读到了原始问题和回答，返回 CONTINUE，唯一动作是 resolve_poi，query 与回答相同。驱动按用户已授予的正常测试授权，以当前任务编号代确认，来源写入确认文件。实际执行器与独立地图返回 UNIQUE。第 3 次模型收到完整原始报告，返回 FINISH、actions=[]；原始目标未被回答替换，也未重放已完成动作。

[真实结果与 usage](../artifacts/purdue/clarification_live_01/test_temp_result.json)、[原始模型问题](../artifacts/purdue/clarification_live_01/response_1.txt)、[实际问答及来源](../artifacts/purdue/clarification_live_01/test_temp_question_and_answer.json)、[正式 Trace](../artifacts/purdue/clarification_live_01/agent.jsonl)均保留。四个独立生产进程、真实 API、真实地图和执行器参与；观察为替身，回答和动作确认由测试驱动提供，未运行网页、飞机、拍照或 HOG。一次成功不能证明任意缺信息情形都能正确澄清。

本轮严格 3 次 API、无重试，费用 **0.00689488 元**；沿用原账本，从 0.12957360 到 **0.13646848 元**，pending=0。Agent 和执行器退出 0；模型与地图在清理 SIGTERM 时退出 1 并输出既有 rclpy ExternalShutdownException，进程均已回收，没有另外修改清理逻辑。原始 API 回复、prompt、目录、旧失败和实际消费全部保留。

已完成本批最小“模型自主提问、回答影响查询、读取结果后结束”验收。网页问答、空中等待、查询返回多候选/失败后的恢复及整个楼顶任务仍未完成；本批不改变执行器失败即停。面试 Q21 补充问答数据流证据，无新故障案例。改动及记录未提交。

## U02c3 网页问答与动作确认实施范围（用户已要求开始）

唯一目标：网页通过现有 AgentBridge 与正式主循环完成目标输入、模型提问、回答和每轮整组确认。前轮尚未提交的 Agent/验收记录保持原样。本批只接 UI 边界，不新增调度器、不改 ROS 接口、不调用新付费 API 或飞行。

现有入口只发送就绪字节，无法区分当前等待的是目标、回答还是确认；snapshot 又以最后一次输入作为新目标，回答或确认会覆盖原始目标并清除既有结果。本批将就绪管道改为单行 JSON：kind、id、token；由输入适配器根据主循环生成的终端提示产生，不读取模型文字来判断能否输入。Bridge 结合已落盘的当前控制事件提供问题或完整动作列表。

网页 POST /api/input 传 run_id、token、kind，回答另含当前 id 和 text，确认另含 id 和 choice(confirm/reject)，取消使用当前 answer 的 choice=cancel。Bridge 在同一锁内核对会话、等待类型、编号和一次性 token，构造既有终端命令并保留原文与转发记录；消费后拒绝重复和过期请求。普通目标含 kind=goal，不能在回答或确认阶段冒充新目标。

网页显示模型原问题、原目标和完整列表；回答/取消与动作确认/拒绝使用独立按钮，历史回放不允许提交。snapshot 按原目标和任务编号关联报告，不能把上一轮成功挂到未执行的新列表。既有地图确认来源校验继续保留。

验证复用 UI 路径/原文/忙碌/旧结果回归，新增 token、过期编号、重复提交、回答后目标保留和新列表不复用旧报告；另启动真实浏览器、真实 HTTP/Bridge/输入适配器/主循环/执行器及地图服务，模型回放此前保存的真实回复且明确标记替身，观察为替身。检查回答进入实际 prompt、确认前零派发、重复点击零重放及历史只读。代码预计约 200 行加必要测试，按接线与浏览器验证分步核对；回滚一起撤回 UI 管道及读取方，不回退前轮 Agent 功能。

## U02c3 网页交互结果

本批完成网页边界接线，保持此前尚未提交的 Agent 问答和真实模型记录。就绪管道现在发送程序等待位置的一行 JSON，Bridge 匹配已落盘的主循环问题/任务记录，再提供给页面；输入在同一锁内核对会话、类型、编号和一次性 token，成功消费后才转发成现有终端命令。完整规则只在[控制契约](../contracts/agent_decision.md#网页提交与终端等待位置对应)维护。没有新增任务调度器或修改 Agent/执行器循环。

同时修正了原 snapshot 把每次输入都当新目标的问题：回答和确认不再覆盖原目标，报告按目标及实际任务编号关联，新的未执行列表不能沿用前一轮成功。历史 JSON Lines 只用于读取旧记录，不用于生产模型回复兼容。当前问题、问答历史、整组参数和确认按钮在实时会话展示；历史只读，页面刷新可恢复等待位置。

UI 回归命令 `.venv/bin/pytest -q tests/operator_ui`，最终 **18 passed**；Ruff 及 app.js 的 node --check 通过。新增覆盖实际子进程 stdin/专用管道的原文保留、旧编号/类型/会话/token/重复提交拒绝，回答后目标保留、新列表不复用旧报告，以及旧异步状态和快照不覆盖新提交。首次 17 通过、1 失败为 DOM 替身只载入前半段 JS、漏载 refresh；补载实际函数后通过，原错误保存于 web_interaction_unit_01，不是浏览器生产代码故障。

额外仅在入口替身测试中临时移除 id 比较，旧编号场景随即出现 DID NOT RAISE；恢复源码后 18 项再次通过。[故障检出记录](../artifacts/purdue/web_input_mutation_01/test_temp_result.json)及原始失败日志保留，没有实际工具、API 或飞行。

实际 Chrome 接线及取消/拒绝验证先保存在 web_interaction_01、web_interaction_02；最终 web_interaction_04 使用运行前源码哈希覆盖全部场景及脚本延迟初始化检查。实际 HTTP、AgentBridge、JSON 输入适配器、已安装主循环/执行器和独立地图服务参与；模型服务回放此前 clarification_live_01 保存的原始真实回复，并明确标注 test_temp_replay，观察为替身，目标/回答/点击由浏览器自动化提供。没有新付费 API 请求，不把回放当作当前真实模型推理。

[最终浏览器断言](../artifacts/purdue/web_interaction_04/test_temp_browser_result.json)、[链路与进程结果](../artifacts/purdue/web_interaction_04/test_temp_result.json)、[问题画面](../artifacts/purdue/web_interaction_04/question.png)、[整组确认画面](../artifacts/purdue/web_interaction_04/confirmation.png)及[查询完成画面](../artifacts/purdue/web_interaction_04/complete.png)均保留。三个目标共回放 6 次模型响应：首个完成问答、确认和真实查询；第二个取消问题；第三个拒绝整组动作。总共只执行一次查询并返回 UNIQUE，只有一个原始报告，没有取消/拒绝后的新增派发。

浏览器还核对旧回答、跨会话确认、重复确认的 HTTP 409，切换历史后确认按钮不可用；重载页面保持同一待确认任务。原目标在回答后不变，原始报告进入第三次模型请求。截图经实际查看，完整参数可阅读；当前问题和待确认列表不重复显示。

web_interaction_03 在连接就绪等待时超时，HTTP 没有 POST /api/connect，也未启动 Agent。失败时未采样点击瞬间的处理函数状态，不能断言唯一根因；静态页面初始按钮可点击已确认。本批改为初始禁用连接按钮，最终浏览器主动拦住 app.js 请求，核对脚本未加载时按钮禁用、点击不启动 Agent；放行脚本并等实际处理函数及入口配置就绪后再完成全部流程。旧失败及原因边界保留在 web_interaction_03。

Agent 与执行器退出 0，地图清理时保留既有 rclpy 退出异常及返回 1，进程均已回收。没有 Gazebo/PX4、拍照、检测、飞行或新 API；HOG 未动。源码及截图证据绑定本地未提交工作树，基线 fae9602；前轮 Agent 及验收改动一并保留，未提交或推送。

面试 Q21 补充网页输入与原目标/报告对应的问题，不增加没有实证的新案例。本批在查询和现有等待协议的网页接线范围完成；完整楼顶任务、飞行安全处置、屋顶/地面人物区分仍未完成。

## 首轮暂不增加几何和相机输入（2026-12-04）

用户明确要求先不提供额外楼顶几何、相机参数或预设观察点，再看实际效果。已同步 M7 U03a1 及首轮试跑依赖；本轮没有新增接口、业务代码、模型请求、仿真或飞行。不能把当前只允许地点查询的工具范围限制，误判为没有这些信息时模型不能规划；实际飞行效果待 U03a2/U03a3 的既有门槛满足后核对。没有新的排错事实，不新增面试案例。

## 相机已有参数接入范围（2026-12-04，用户已要求可以提供就提供）

用户补充决定：相机模块已有且能验证的参数应提供给 Agent；之前暂缓项中的楼顶几何和预设观察点继续暂缓。当前 CameraInfo 已随照片保存，但规划前不能直接读取。本批复用相机帧缓存和 Observation 服务类型，由 CapturePhotoServer 提供只读 get_camera_observation，RosAgent 在规划前读取并放进 prompt；不改地图、拍照/检测响应格式或 Safety/飞行动作范围。

新增输入是相机原始标定和图像配对来源，缺少安装外参仍为 unknown。camera 和 Agent 的提供方/调用方属于本次用户明确授权的接线范围，一起修改，预计约 70 行生产代码加边界与正式主入口测试；不新建任务组件。现有拍照回归负责帧、保存及失败条件；新增覆盖元数据不拍照即可到模型、无相机不阻断既有规划、坏/旧参数不冒充有效、外参不伪造。

验证先直接检查缓存边界，再通过正式 main、真实 CameraInfo 读取服务及 ROS 订阅验证输入到实际 prompt。相机消息、飞行观察和模型使用明确替身，不将其当作实测镜头标定；不新增 API 请求、仿真或飞行。收尾重建安装包，回滚一起撤回新相机观察服务、调用及 prompt 段，保留已有相机拍照接口。

## 相机已有参数接入结果

已在 CapturePhotoServer 增加只读 get_camera_observation，复用已有帧缓存、Clock 和 valid_frame；RosAgent 在有效飞行观察后读取，单独放入 CameraParameters。原始 CameraInfo 的尺寸、K/D/R/P、畸变模型、frame_id、时间戳及 ROI/binning 可在规划前获得。机体到相机安装外参为 null，光学坐标约定为 unverified；不提供楼顶几何或预设观察点，也不从标定推断楼顶覆盖。

新增直接缓存边界检查覆盖有效配对、旧帧、时钟回退、坏内参。正式 main 测试通过实际 ROS 发布 Image/CameraInfo/Clock，经相机订阅、只读服务和 RosAgent 进入实际 LLM 请求；消息、飞行观察和模型是明确替身，不是实测镜头校准。没有飞机位置发布，参数仍可用；拍照流程被设为调用即失败，测试证实零调用且输出目录为空。

验证命令：

```bash
ROS_DOMAIN_ID=99 ROS_LOG_DIR="$PWD/artifacts/purdue/camera_parameters_01/ros_logs" bash scripts/test_workspace.sh -q -o addopts= tests/integration/agent_round tests/ros/vehicle/test_capture_photo_server.py tests/unit/test_question_session.py tests/unit/test_human_session_feedback.py tests/unit/test_agent_decision.py --basetemp="$PWD/artifacts/purdue/camera_parameters_01/test_temp_pytest"
```

**150 passed, 3 skipped**，82.47 秒。既有无相机入口、拍照及检测故障回归保留通过；跳过专用付费模型及干净安装用例。Ruff 通过，mypy 对 camera/components、camera/workflows、agent/components、agent/workflows 共 13 个文件通过；首次 mypy 命令误用点号作为路径造成重复 __main__，改为目录路径后通过，没有改业务代码规避错误。

[实际 prompt 的相机参数及结果](../artifacts/purdue/camera_parameters_01/test_temp_result.json)和[完整回归日志](../artifacts/purdue/camera_parameters_01/test_temp_pytest.log)保留。已重建 autonomous_flight_agent 并逐字节核对四个变动生产文件与安装副本一致。未改拍照/检测输出格式、地图或飞行允许范围，没有 API、仿真、飞行或 HOG 改动。前轮未提交改动保留，本批未提交。


## 远起点试跑（2026-12-05，用户要求）

目标：避免在目标楼旁起飞就能拍到屋顶，检查真实导航距离。仅将 `configs/purdue/resources.json` 的 ENU 出生点由 `(-240,-275,0.2)` 改为 `(-190,-240,0.2)`，朝向保持原值；不改地图、配准或 Safety。回滚恢复原出生点并重启仿真。

离线初查：目标代表点距离约 88 米，建筑网格二维投影最近距离约 65 米。检查只覆盖冻结建筑网格，不等于动态避障或完整飞行安全证明。候选检查保存在 `artifacts/purdue/far_spawn_01/test_temp_candidates.json`。本轮模型原始规划不注入预设航点。


结果：6 项资源准备回归通过，正式准备脚本返回新出生点；真实 Gazebo 中飞机 x=-190、y=-240，PX4 全部记录均为落地、未解锁。保留[实际位置](../artifacts/purdue/far_spawn_01/test_temp_initial_pose.txt)、[地面画面](../artifacts/purdue/far_spawn_01/test_temp_ground_view.jpg)及[汇总](../artifacts/purdue/far_spawn_01/test_temp_result.json)。

正式 UI、真实模型与地图进行了两条目标尝试，共 7 次模型请求。第一条把 UNIV 填入 area，未命中后重复追问，测试侧取消。第二条明确校园信息后正确查询到唯一地点，但又重复按 ID 查询，第四次决策仅提出起飞；测试侧拒绝该列表，避免无后续决策额度时升空。没有执行起飞、导航、拍照或返航，不能报告远距离任务通过。查询问题及逐次原始 prompt/response 均保留，本批未修改 Agent 规划或增加额度。

测试准备将 MPC_XY_VEL_MAX 临时由 12 降到 3 m/s，地面试跑结束后恢复 12；Safety 始终不变。实际新增模型费用 0.03193584 元，累计账本 0.24293032 元、无 pending，未重置预算。下一步需处理模型重复查询及动作列表安排；不扩建搜索模块。本批未提交或推送。
