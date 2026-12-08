# 统一工具契约

本文件定义 Agent 可用工具的功能、输入输出、完成条件、限制、验收要求及 ROS service 映射，供 Agent 开发负责人和工具提供方共同确认。按工具职责组织；实施日志和版本证据由 `plans/` 维护。

工具的业务语义以本文件为准；ROS 传输字段和序列执行协议见 [ROS 服务契约](rosllm_services.md)。Safety 规则与 Backend 内部模型分别由对应契约维护。工具存在于文档中不等于已实现或已接入。

Agent 的继续、等待、结束和失败属于主入口控制，定义见[Agent 轮次控制契约](agent_decision.md)（终端问答和查询已接通）；它们不属于原子工具。

## 工具清单

| 工具 | 功能 | 详细定义 | 状态与证据 |
|---|---|---|---|
| `takeoff` | 起飞到指定高度 | [飞行动作](#飞行动作) | 已接入；[M5 受控 SITL](../plans/M5.md#4c-收口审查) |
| `goto` | 飞到指定局部位置 | [飞行动作](#飞行动作) | 已接入；[M4 受控场景](../plans/M4.md#收口结论) |
| `hold` | 在当前位置保持有限时长 | [飞行动作](#飞行动作) | 已接入；[M4 受控场景](../plans/M4.md#收口结论) |
| `rtl` | 返回 Home 并降落 | [飞行动作](#飞行动作) | 已接入；[M6 飞行交付](../plans/M6.md#t07b-唯一交接索引2026-11-19) |
| `land` | 降落并确认上锁 | [飞行动作](#飞行动作) | 已接入；[M5 受控 SITL](../plans/M5.md#4c-收口审查) |
| `capture_photo` | 保存本次请求后的新照片及来源 | [拍照](#capture_photo)、[新鲜度](#采集有效性) | 已接入；[M6 交接](../plans/M6.md#t07b-唯一交接索引2026-11-19) |
| `inspect_image` | 检测紧邻前项照片中的人物 | [图片检测](#inspect_image) | 已接入；固定场景范围见同上 M6 交接 |
| `resolve_poi` | 按名称查询本地地点目录 | [地名查询](#resolve_poi) | 已接入默认空目录与显式校园目录；[查询验证范围](../plans/M7.md#u02a2b-校园真实目录接线2026-12-03) |

状态描述只涵盖所链接的验证范围，不代表一般可靠性或完整任务通过。新鲜度、输出字段和失败码以下方对应章节为准，索引不重复定义。

## 开发职责

Agent 开发负责人定义任务所需能力、参数与结果语义、调用限制和验收要求，负责工具注册、参数构造、结果消费、失败处理及交付。工具提供方负责模块内部实现与约定的业务效果；双方共同确认接口及可用证据。

本项目地名查询采用本地预设数据，不开发通用地名搜索、视点规划或导航算法。预设地点须对应实际地图与仿真对象；Agent 仍需实际调用查询并处理结果，不能预设动作顺序或检测答案。视点覆盖是否满足任务另由 [M7 U03](../plans/M7.md#43-完成楼顶观察和结果交付)验证。

## 共用调用约定

动作描述由 [Registry](../behavior_executor/components/registry.py)提供，允许调用的服务名由[共享白名单](../agent/config/atomic_action_library.yaml)配置；这些说明不代替工具实现或运行证据。

执行器逐项调用，失败或调用异常即停止，不派发后续项；无自动重试或公开取消协议。客户端超时不能证明服务端已取消，更不能证明飞机停止或返航。逐项原始结果及持久交付见 [行为结果交付](rosllm_services.md#结果交付)。

物理动作须经过 Gate；安全规则由 [Safety 契约](safety_contract.md)定义，Backend 内部批准命令与执行结果由 [Skill 契约](skill_contract.md)定义。工具文档只定义公开能力与使用条件，不另建安全规则。感知和查询工具不产生飞行批准凭证。

## ROS service 映射

当前工具复用 `rosllm_srvs/srv/AtomicAction`，服务名选择工具，`input` 承载该工具的业务参数 JSON，`output` 承载业务结果 JSON。两者的具体字段由下方工具章节定义；`prev_output` 的传递及序列封装由服务契约定义。

| 工具 | ROS service 名 | 服务端入口 | 接入状态 |
|---|---|---|---|
| `takeoff`、`goto`、`hold`、`rtl`、`land` | 分别为同名服务 | [flight_atomic_action_server.py](../vehicle/adapters/ros2/flight_atomic_action_node.py) | 已接入 |
| `capture_photo` | `capture_photo` | [capture_photo_server.py](../camera/adapters/ros2/capture_photo_node.py) | 已接入 |
| `inspect_image` | `inspect_image` | [inspect_image_server.py](../perception/adapters/ros2/inspect_image_node.py) | 已接入 |
| `resolve_poi` | `resolve_poi` | [map/entrypoints/resolve_poi_service.py](../map/entrypoints/resolve_poi_service.py) | 已接入，目录由操作者选择 |

业务参数不允许携带服务地址、Authority 或安全限制。新增工具须同步服务提供方、Registry、白名单及正式装配；仅更新这张映射表不能证明生产接入。

## 飞行动作

状态：五个服务已接入，受控场景证据见工具清单；功能定义不扩大既有验证范围。

### 功能定义

五个动作由 `flight_atomic_action_server.py` 发布，复用既有 Safety Gate 和 PX4 Backend。Agent 选择动作并构造参数，飞行模块完成控制与状态判定；PX4 接收 ACK 不能代替实际完成。以下描述核对了当前 `flight_execution_backend.py`，不是新增飞行行为。

| 工具 | 功能及使用条件 | Backend 当前完成条件 | 默认执行预算 |
|---|---|---|---|
| `takeoff` | 从满足安全起飞条件的地面状态起飞至目标高度 | 已解锁、未落地，局部高度与目标高度误差不超过配置容差（默认 0.5 米） | 30 秒 |
| `goto` | 在允许的空中状态飞到指定局部坐标；不解析地名或规划避障路径 | `OFFBOARD`、位置有效，水平误差不超过请求的接受半径，高度误差不超过配置容差（默认 0.5 米） | 60 秒 |
| `hold` | 在允许的空中状态保持本次保持目标位置，持续指定有限时长 | `OFFBOARD`、位置有效，水平和高度误差均在配置容差内（默认各 0.5 米），连续保持达到请求时长；超出容差重新计时 | 30 秒 |
| `rtl` | 执行 PX4 返回 Home 并自动降落；成功后无需补一次 `land` | 本次等待期间已观察到 `AUTO_RTL`，随后 `landed=true`、`armed=false` | 120 秒 |
| `land` | 执行 PX4 降落行为；不负责先飞回 Home | `landed=true`、`armed=false` | 90 秒 |

表中预算来自 Registry，模型不能覆盖；外层 ROS 调用等待与内部执行预算是不同层次，不能用外层等待延长内部预算。前置安全检查仍以 Safety 契约为准；本表不把 Registry 元数据当作已经通过检查。

`rtl` 当前完成条件不额外核对 Home 水平距离；到点/保持判定也不证明避障、全程持续安全监测或完整任务完成。M7 对返航位置、屋顶覆盖等业务结果的验收不能仅凭工具 `success` 替代。

### 请求

- 服务名为 `takeoff`、`goto`、`hold`、`rtl`、`land`；服务名决定 Skill，不从 `input` 读取 Skill 名。
- `input` 必须是单个 JSON 对象的文本。除下表注明外，字段和值按现有 [Skill 参数模型](../vehicle/contracts/skill_model.py)校验；未知字段失败。
- `prev_output` 是上一个动作的原始输出文本，只保留传递事实，不解析为飞行参数或授权。
- `input` 不得指定安全限制、Authority、状态 ID、Proposal/Execution ID 或超时。

| 服务 | `input` 示例 | 参数要求 |
|---|---|---|
| `takeoff` | `{"target_altitude_m":10.0}` | `target_altitude_m`：必填正数高度，米，使用下文的高度约定 |
| `goto` | `{"latitude_deg":40.42527,"longitude_deg":-86.91519,"altitude_m":10.0,"acceptance_radius_m":1.0}` | 四个字段必填；公开输入使用 WGS84 经纬度，导航转换为相对 PX4 局部原点的北/东米制目标位置，不是相对当前位置的增量；高度和水平接受半径为正数，单位均为米 |
| `hold` | `{"duration_s":1.0}` | MX-4 服务要求 `duration_s` 为正数秒；现有 `HoldArgs` 允许省略或传 `null`，服务入口须额外拒绝这两种输入 |
| `rtl` | `{}` | 无参数 |
| `land` | `{}` | 无参数 |

公开高度使用便于人理解的正数相对高度，沿用本项目本地 Home 原点约定，不传原始 NED `z` 或 AMSL 数值。PX4 适配器转换为 NED 向下轴；Takeoff 的 `NAV_TAKEOFF.param7` 使用有效 Home AMSL 加目标相对高度，缺少有效 Home 时不能直接把相对高度写入该参数。当前完成判定使用局部 `-z`，不宣称任意局部原点重置后仍与 Home 高度等价。

所有参数模型拒绝未知字段、NaN 和无穷数。内部 `HoldArgs` 的 `None`/缺省历史语义只属于 Backend，不能通过公开 `hold` 服务发起无限保持。

### 响应

- `success=true` 当且仅当 Safety 决策为 `APPROVE`，且 `SkillResult.status=SUCCEEDED`。
- `output` 始终是 JSON 对象文本，包含下表字段；未产生的 ID、状态和失败码为 `null`，未产生 Safety 决策时 `reason_codes=[]`。
- 动作完成职责见 [执行结果契约](skill_contract.md#执行结果)。当前响应仍保留固定为 `INCONCLUSIVE` 的 `verification` 占位字段；它不参与 `success` 判断，也不代表存在独立 Verification 节点。

| `output` 字段 | 类型 | 含义 |
|---|---|---|
| `source` | string | 固定为 `flight_atomic_action_server` |
| `proposal_id`, `decision_id`, `execution_id` | string 或 null | 已产生的追踪 ID |
| `reason_codes` | string 数组 | Safety 决策的原始原因码 |
| `execution_status` | string 或 null | `SkillResult.status` 的原始值 |
| `failure_code` | string 或 null | `SkillResult.failure_code` 的原始值 |
| `error_code` | string 或 null | 服务入口或调用异常码 |
| `verification` | string | 固定为 `INCONCLUSIVE` |
| `navigation` | object 或 null | goto 转换证据，字段见[地理目标导航](#地理目标导航2026-12-05-修订)；其余情况 null |

执行 ID 的生成顺序见 [Safety 契约](safety_contract.md#safety-decision)。拒绝和 Trace 写入失败时 `execution_id=null`；正常返回的执行结果提供其执行 ID。

### 失败语义

| 条件 | `success` | `error_code` | Safety/执行字段 |
|---|---|---|---|
| JSON 无法解析、解析结果不是对象 | `false` | `INVALID_INPUT` | 无决策、无执行 |
| `hold` 缺少有效正数 `duration_s` | `false` | `INVALID_INPUT` | 无决策、无执行 |
| goto 地理输入无效或参考原点不可用 | `false` | `INVALID_INPUT` 或 `LOCAL_REFERENCE_UNAVAILABLE` | 无审批、无执行，详细条件见导航契约 |
| 其余参数违反 Skill 模型 | `false` | `null` | Gate 决策包含 `INVALID_SCHEMA` 原因码，可同时含其他检查原因；写入 Trace，不执行 |
| Safety 拒绝 | `false` | `null` | 返回原始决策及原因码，不执行 |
| Backend 返回非 `SUCCEEDED` 的 `SkillResult` | `false` | `null` | 返回执行状态与失败码 |
| 状态读取、Trace 写入或 Backend 调用抛出异常 | `false` | `SERVICE_ERROR` | 只返回服务已取得的字段，未知字段为 null；Trace 写入失败时不得派发 |

生产 Authority 来源及 V1 授权假设以 [SPEC 第 5 节](../SPEC_DEV.md#5-安全不变量)为准；受控 SITL 的实际调用证据见 [M5 收口审查](../plans/M5.md#4c-收口审查)。

### 功能验收与证据

验收须保留正式服务请求、Safety 决策、执行结果和对应状态，分别核对上表完成条件。拒绝、Trace/状态读取失败、PX4 拒绝和执行超时均不能成功，且执行器不继续后项。已有测试与受控 SITL 范围见 [M4 收口记录](../plans/M4.md#收口结论)，不以替身测试替代飞行证据。

`goto` 需核对实际目标位置，`hold` 需核对连续保持区间，`rtl/land` 需核对落地上锁；仅服务可达、ACK 接受或动作序列返回成功不足以证明业务目标完成。新任务仍须按对应阶段要求独立验收。

## capture_photo

状态：已接入；提供新照片及可核对的文件引用。

### 功能定义

调用方请求拍一张照片时，服务取得符合 [采集有效性要求](#采集有效性)的新图，连同相机参数、时间和实际飞机位置保存到磁盘，返回后续检测服务可读取的文件引用。

Agent 负责在任务所需时机调用；拍照模块负责取得新图、保存与来源核对。它不负责寻找观察位置、判断屋顶覆盖或报告人员结论；具体成像质量与业务覆盖须由实际任务验收。

### 约束

复用 `rosllm_srvs/srv/AtomicAction`，不修改 `.srv`。沿用冻结相机和 采集有效性的时间要求，不增加图像识别、三维定位、飞行指令、自动重试或 Observation 图像输入。

### 请求

服务名为 `capture_photo`，`input` 必须是 JSON 空对象文本 `"{}"`；非法 JSON、其他 JSON 类型及非空对象均失败。`prev_output` 保留执行器传递事实，拍照服务不解析它，不用上一动作的目标坐标代替实测位置。

调用方不能指定相机、文件路径、图片 ID、时间戳、新鲜度或等待时长。输出目录由操作员启动服务时设置，见下文运行方式。

### 成功响应

`success=true` 表示照片和配套 JSON 均已保存、能重新读取且内容对应。`output` 为 JSON 对象文本，字段如下；此格式同样用于失败响应。

| 字段 | 类型 | 成功时的内容 |
|---|---|---|
| `source` | string | 固定为 `capture_photo_server` |
| `photo_id` | string 或 null | 服务为本次拍照生成的 UUID，不是任务 ID |
| `image_path` | string 或 null | 已保存 PNG 的绝对路径 |
| `metadata_path` | string 或 null | 配套 JSON 的绝对路径 |
| `sha256` | string 或 null | 已保存 PNG 文件的 SHA-256，用于后续读取时核对文件 |
| `error_code` | string 或 null | 成功为 null，失败见下表 |
| `message` | string | 面向人的结果说明；程序不得靠解析此文本判断结果 |

下一项 `inspect_image` 从紧邻前项的 `prev_output` 获取这些字段，实际读取并核对图片；检测请求见[图片检测](#inspect_image)。引用只包含小型 JSON，不通过服务返回图片字节或模型预填的图片 ID。

### 保存内容

操作员指定的输出目录中，每次成功拍照生成独立子目录 `<photo_id>/`，包含 `image.png` 与 `metadata.json`。PNG 由选定 Image 的 RGB 像素无损编码；不裁剪、缩放或标注。

配套 JSON 保存下列信息，供操作员和后续检测程序核对来源；字段定义在本节维护，不在阶段记录重复。

| 字段 | 保存的内容 |
|---|---|
| `schema_version` | 整数 1，用于读取方识别格式 |
| `photo_id`、`image_path`、`sha256` | 与服务响应相同 |
| `image` | 源话题、`stamp_ns`、`frame_id`、`width`、`height`、`encoding`、`step` |
| `camera_info` | 源话题、原始 CameraInfo 全部字段；数组转为 JSON 数组 |
| `timing` | `clock_ns`；`request_monotonic_ns`、`image_received_monotonic_ns`、`selected_monotonic_ns`、`position_received_monotonic_ns`；`process_id` 为本次服务进程启动时生成的 UUID |
| `vehicle_position` | 下文规定的 PX4 来源、原始时间、局部位置、局部原点参考及重置次数 |

`image.stamp_ns`、CameraInfo 时间和 `timing.clock_ns` 使用 Gazebo 仿真时间；单调时间仅在同一个 `process_id` 内比较，不跨进程比较，也不与仿真时间或 PX4 源时间直接相减。图片的源时间戳是采集时间来源，不用保存时间覆盖。

### 飞机位置

拍照节点直接订阅 `/fmu/out/vehicle_local_position` 的 `px4_msgs/msg/VehicleLocalPosition`，使用 best-effort QoS。选定图片时，取此前最近收到的位置消息；其本地接收时间距选图时刻不得超过 0.5 秒，`xy_valid`、`z_valid` 必须为真，`x/y/z` 必须为有限值。缺失、无效或过期时本次失败，不继续保存。

`vehicle_position` 保存 `source_topic`、`source_type`，以及原始消息的 `timestamp`、`timestamp_sample`、`x/y/z`、`xy_valid/z_valid`、`ref_timestamp/ref_lat/ref_lon/ref_alt`、`xy_global/z_global`、`xy_reset_counter/z_reset_counter`。局部位置单位为米，采用 PX4 NED 坐标；无效的全局参考数字以 null 保存，不将其当作可用 GPS 坐标。

该记录只说明“选定图片时最近收到的飞机位置”。没有完成 PX4 与相机时间同步、曝光时刻插值或相机外参转换，不能称为精确曝光位置或目标位置。不得使用场景真值、模型输入或 `prev_output` 中的坐标填充它。

现有 `WorldState` 的 `source_timestamp_us` 是多个 Topic 的最大时间戳，并非位置消息独有的采样时间；本服务为保留原始位置时间直接订阅该 Topic，不修改现有状态聚合器或飞行 Safety。

### 保存过程和失败

服务先取得新图和对应参数，按上节要求检查位置，再生成 UUID，在输出目录下的临时子目录写入两份文件。文件关闭后重新读取，确认 PNG 可解码且像素对应，JSON 可解析且引用、时间与哈希一致；最后在同一文件系统将临时目录重命名为 `<photo_id>/`，之后才能返回成功。不覆盖已有文件，不生成通用媒体注册服务。

写入结束前若已观察到时钟回退，按[采集有效性](#采集有效性)要求终止本次拍照，不返回可用引用。异常时尽力清理本次临时文件；清理失败写入服务日志，不把残留文件报告为成功。操作员只能将成功响应返回的引用用于后续步骤，不扫描临时目录推断成功。

采集有效性的 5 秒只限制等待新图的时间。磁盘写入不承诺硬实时截止；执行器现有调用超时仍有效，超时后不自动重试。V1 没有取消协议，调用方超时不代表已取消服务端写盘；可能存在未交付的文件，不能据此继续派发下一动作。成功不承诺断电后的持久性。

失败时 `success=false`，响应中的 `photo_id/image_path/metadata_path/sha256` 均为 null，`error_code` 非空，`message` 解释原因。检查顺序为输入、服务忙、时钟/重置状态、等待图片、位置、保存；先失败的步骤决定错误。

| `error_code` | 条件 |
|---|---|
| `INVALID_INPUT` | 请求不符合上文格式 |
| `BUSY` | 另一次拍照正在等待或保存；不排队、不覆盖该请求的缓存与文件 |
| `CLOCK_UNAVAILABLE` | 请求时未取得 采集有效性要求的有效时钟/基线 |
| `CLOCK_RESET` | 本进程已观察到时钟回退；按 采集有效性要求等待操作员重启 |
| `FRAME_TIMEOUT` | 采集有效性 等待期限内没有符合要求的图像和参数对 |
| `POSITION_UNAVAILABLE` | 选图时位置缺失、过期、无效或坐标非有限值 |
| `SAVE_FAILED` | 编码、写入、重新读取核对或最终重命名失败 |
| `SERVICE_ERROR` | 未归入上述条件的内部异常；不返回部分成功 |

运行中时钟停止前进但没有回退时，图像不再通过 采集有效性 检查；请求到期返回 `FRAME_TIMEOUT`。发生并发请求时允许第二个请求立即返回 `BUSY`，同时必须继续处理相机与时钟订阅，不能由等待中的服务回调阻塞这些消息。

### 运行方式和对象职责

入口为 `ros2 run autonomous_flight_agent capture_photo_server --output-dir <目录>`，默认目录为启动工作目录下的 `artifacts/photos`。启动时解析成绝对路径并检查可创建、可写，失败则非零退出且不发布服务；运行中写入仍可能失败，按 `SAVE_FAILED` 返回。输出目录只由操作员配置，不由模型控制。

入口创建一个拍照节点，节点持有 Image、CameraInfo、Clock、位置订阅，有限大小的消息缓存和单次拍照状态；收到请求后调用正式业务函数检查图片并保存。不提前建立第二套任务调度器、通用媒体平台或独立校验节点。

ROS 包已声明 `sensor_msgs`、`rosgraph_msgs`、消息转 JSON 所需的 `rosidl_runtime_py` 和 PNG 编码依赖 `python3-pil`，复用已有 `rclpy`、`px4_msgs`、`rosllm_srvs`；不修改核心 Python 包依赖。入口显式使用仿真时间。所有业务源码及调用它的测试纳入版本控制范围，原始图片和大体积运行日志保留在 `artifacts/`。

当前拍照数据流如下；直接服务调用与 Agent 调用的证据范围见工具清单：

```text
[操作员 ROS 客户端] --AtomicActionRequest(input="{}", prev_output="")--> [拍照节点]
[Gazebo 相机桥接] --Image、CameraInfo、Clock--> [拍照节点]
[PX4 ROS 2 输出] --VehicleLocalPosition--> [拍照节点]
[拍照节点] --PNG、配套 JSON--> [本地输出目录]
[拍照节点] --AtomicActionResponse(success, output=文件引用或错误)--> [操作员 ROS 客户端]
```

### 验收

| 场景 | 验收证据 |
|---|---|
| 真实地面拍照 | 从正式入口启动，通过 ROS 服务调用取得成功响应；重新读取 PNG 和 JSON，核对像素、源时间、相机参数、实际 PX4 位置来源、文件哈希与返回引用。不能只直接调用保存函数。 |
| 旧图、无图与参数不匹配 | 让正式业务函数和服务拒绝不符合 采集有效性的数据；明确区分构造的消息输入与真实相机断流，不再用另一份测试专用判断函数代替业务代码。 |
| 暂停与重置 | 正式服务在时限内失败；已观察到回退后缓存作废、后续请求拒绝，操作员按 采集有效性的重启方式恢复。替身或构造时钟只证明对应边界。 |
| 无效位置 | 缺失、过期、无效坐标不能成功；保存的坐标不能取自请求或前项输出。 |
| 保存失败与并发 | 目录不可用、写入/核对/最终重命名失败时无成功引用；并发请求不串图、不覆盖，忙时明确失败。故障注入须说明替换范围。 |
| 重复拍照 | 同一进程连续拍两张，取得各自请求后的图像、不同 UUID 和独立文件；先前文件内容保持不变。 |

已接入范围及实测证据见 [M6 交接索引](../plans/M6.md#t07b-唯一交接索引2026-11-19)。

### 采集有效性

#### 目的

供操作员发起单次拍照时使用，防止把请求前缓存、过期图像或重置前数据作为本次有效采集。成功采集的保存与媒体引用语义由[拍照保存要求](#保存内容)定义，本节只定义候选帧是否有效。

#### 约束

仅适用于当前冻结的单相机、单发布者和仿真时间模式；话题、方向、QoS 仍以桥接 YAML 为准。不向 Observation 传图，不增加服务字段，不增加飞行或自动恢复行为。

#### 功能要求

| 编号 | 要求 |
|---|---|
| C1 请求基线 | 接收请求时记录本地单调时间、最新有效仿真时间及此前最高图像时间戳。不得立即返回已有缓存；候选图像须在请求后接收，且源时间戳严格大于请求时的仿真时间与此前最高图像时间戳。基线未就绪时本次失败，不改用墙钟。 |
| C2 时钟有效 | 已收到非零 `/clock`，最近一次严格前进距当前本地单调时间不超过 1 秒。图像时间戳必须为正，且满足 `0 <= 最新仿真时间 - 图像时间戳 <= 0.5 秒`。图像先于对应时钟到达时可以等待，不能立即判有效。 |
| C3 接收新鲜度 | 作出候选帧有效判断时，距图像接收的本地单调时间不超过 0.5 秒。源时间戳和本地接收时间分别记录，不跨时钟相减；新收到的旧图不能只凭接收时间通过。 |
| C4 图像与参数 | Image 与 CameraInfo 的源时间戳完全相同，非空 frame_id 和宽高一致。冻结模式只接受 1280×960、rgb8、每行 3840 字节且数据长度完整的图像；相机参数值有限，K/P 的焦距为正且 K[8]=1。不借用另一时间戳的参数。 |
| C5 重置失效 | 任意一次已观察到的 `/clock` 回退立即清除图像/参数缓存，终止进行中的采集，并禁用后续采集，直到操作员在稳定的新仿真运行中重启采集进程。禁止在同一进程内自动恢复，避免遗留消息重新污染缓存。 |
| C6 有界等待 | 从请求接收起最多等待 5 秒本地单调时间，在此期限内选择最早满足 C1–C5 的图像/参数对。无图、旧图、重复帧、参数缺失/不匹配和无效像素布局均不得产生有效候选；到期明确失败，不延长截止时间，不回退到旧缓存。 |

上述数值是本项目已确认的功能默认值，不是 ROS/Gazebo 的保证或实测性能结论；后续仅能通过另行评审修改，模型输入不得覆盖这些值。

#### 边界

Image/CameraInfo 不含仿真运行标识，仅靠时间戳不能识别所有重启或延迟跨运行消息。操作员重启/重置世界时必须停止旧桥接和采集进程，在新世界稳定后重新启动；不得在飞行中执行世界/时钟重置。C5 只保证对已观察到的回退作出拒绝，不宣称能检测未观察到的重启。

源 frame_id 沿用现有桥接转换结果；一致性检查不证明它符合 optical frame 约定。本节不提供目标三维位置、飞行位置关联或落盘成功保证。

#### 验收

| 场景 | 预期判定及新增证据 |
|---|---|
| 正常真实消息 | 通过正式相机桥接入口采集请求前后消息，以原始消息、源/接收时间与判定记录核对 C1–C4；复用已有原生像素对应证据，不重复将桥接连通性算作新增能力。 |
| 缓存与时限 | 请求前缓存、请求后才送达的旧时间戳、重复帧、未来帧、无图和参数错配均不构成有效候选；期限后失败。验证本次请求的新鲜度边界。 |
| 阈值 | 核对 0.5 秒与 1 秒边界等于阈值时允许、超出时拒绝；请求基线时间戳相等时拒绝；5 秒截止时及之后不成功。 |
| 时间停止与重置 | 暂停/断流后不得无限等待；回退后缓存清空、当前请求失败，恢复发布也不自动解禁。实际重启按操作员生命周期验证，不在飞行中重置。 |

采集有效性 可用真实消息记录及明确标注的边界输入检查判据的可执行性；测试专用判定器通过不证明生产缓存或服务拒绝已实现。须通过实际采集入口验证上述服务行为。

## inspect_image

状态：已接入固定场景单图人物检测，不代表一般识别准确率。

### 功能定义

让执行器调用一次 `inspect_image` 后，得到紧邻前项所拍图片的检测结果，能核对图片来源，并明确区分未检出与检测失败。

Agent 负责提供约定类别并消费实际结果；检测模块负责读取本次照片、运行检测器并输出框与分数。当前只支持单图人物检测，不支持车辆、屋顶/地面归属判定或全屋顶覆盖证明。楼顶人员检查的业务效果仍由 M7 U03 验收，不能仅凭调用成功或空检测列表判定屋顶无人。

### 约束

复用 `rosllm_srvs/srv/AtomicAction`，不修改 `.srv`。检测是感知原子动作，不生成飞行执行凭证，不改变 Gate、飞行动作或序列失败即停行为。不向 Observation 或 LLM 传图片，不增加条件分支、自动重试、三维定位或检测器训练。

### 假设

拍照与检测服务在同一主机，操作员配置相同的照片根目录；图片及元数据在消费期间保持不变。检测结论仅描述这张图片，不表示当前持续可见、整个区域无人或目标的地理位置。

### 已接入调用链

当前检测数据流如下；实际有人入口与固定场景证据范围见工具清单。

```text
[SequenceExecutor] --AtomicAction.Request(input=类别, prev_output=前项拍照输出)--> [InspectImageServer]
[InspectImageServer] --图片和元数据读取请求--> [本地照片目录]
[本地照片目录] --PNG 字节、metadata.json--> [InspectImageServer]
[InspectImageServer] --已核对图片的 BGR 像素及固定参数--> [OpenCV HOG 检测器]
[OpenCV HOG 检测器] --检测框及原始 SVM 分数或异常--> [InspectImageServer]
[InspectImageServer] --AtomicAction.Response(success, output=检测结果或错误)--> [SequenceExecutor]
```

### 对象职责与依赖

`flight_agent_ros/inspect_image_server.py` 入口创建并持有 `InspectImageServer` 节点。节点发布 `inspect_image` 服务，每次只处理一个请求；收到有效请求后启动一次有期限的本地检测子进程，子进程读取并核对文件、创建 HOG 对象、执行检测，将结果返回节点。节点负责响应、超时终止与回收，不持有跨请求的图片缓存，也不建立任务循环。

ROS 包声明系统 `python3-opencv` 依赖，沿用 T01c 已验证的 CPU、单 OpenCV 线程、内置默认人物检测器与工具版本，不下载权重。启动时检查 OpenCV 可导入、版本与内置系数匹配 T01c 记录，并能创建检测器；不满足时非零退出且不发布服务。

### 请求与响应

服务名为 `inspect_image`，`input` 必须是单个 JSON 对象文本 `{"target_class":"person"}`。`target_class` 必填且只接受 `person`，其他字段拒绝；不允许模型指定路径、媒体 ID、阈值、工具版本或调用预算。

`prev_output` 必须能解析为[拍照成功响应](#成功响应)：`source="capture_photo_server"`、`error_code=null`，且 `photo_id/image_path/metadata_path/sha256` 均有效。`photo_id` 为 UUID，路径为绝对路径，哈希为 64 位十六进制文本。空输出、失败响应或其他动作输出均拒绝；不向前搜索历史照片、不扫描目录选择最新图片。序列中 `inspect_image` 必须紧接 `capture_photo`。

读取方按[拍照](#capture_photo)的 `<照片根目录>/<photo_id>/image.png` 和 `metadata.json` 布局核对路径；解析后的路径必须仍在该根目录和对应照片子目录内。读取元数据，要求 `schema_version=1`，`photo_id/image_path/sha256` 与引用一致。读取 PNG 一次，对同一份字节计算哈希并解码，防止核对一份文件却检测另一份内容；哈希须与引用一致，图像须为拍照输出的 RGB、1280×960 PNG，元数据宽高与图像相同。

解码后只做 RGB 到 BGR 的颜色通道转换，保持原尺寸，不裁剪、不缩放、不画框覆盖原图。当前固定检测参数为：`hitThreshold=0`、`winStride=[8,8]`、`padding=[8,8]`、`scale=1.05`、`groupThreshold=2`、`useMeanshiftGrouping=false`。这些是项目已确认的参数；接口依据见 [OpenCV 4.6 HOGDescriptor](https://docs.opencv.org/4.6.0/d5/d33/structcv_1_1HOGDescriptor.html)。

`output` 始终为 JSON 对象文本，字段如下；不得输出 NaN 或 Infinity。

| 字段 | 类型 | 成功时的内容 |
|---|---|---|
| `source` | string | 固定为 `inspect_image_server` |
| `photo_id`, `image_path`, `metadata_path`, `sha256` | string 或 null | 已读取并核对的拍照引用，不生成新的照片 ID |
| `target_class` | string 或 null | 本次检查的 `person` |
| `tool` | object 或 null | `name="opencv_hog_default_people"`、实际 `opencv_version`、`coefficients_sha256`、`device="CPU"`、`opencv_thread_cnt=1` 以及上述 `parameters` 对象 |
| `detections` | object 数组或 null | 每项为 `{"class":"person","xywh":[x,y,w,h],"svm_score":有限数值}`；未检出时为 `[]` |
| `detection_cnt` | integer 或 null | 等于 `detections` 长度；未检出时为 0 |
| `error_code` | string 或 null | 成功为 null，失败见下表 |
| `message` | string | 面向人的说明，程序不解析此字段判断结果 |

`xywh` 使用原图像素坐标，原点在左上角，x 向右、y 向下；均为整数，宽高为正，框必须位于原图范围内。`svm_score` 保留检测器原始分数，不称为概率，不额外变换或筛选检测结果。工具返回框与分数长度不一致、非有限分数或无效框时按检测失败处理，不静默丢弃异常项。

`success=true` 只表示图片核对和检测调用完成、输出有效；有检测框时表示检出，空列表只表示该工具在这张图片上未检出。两者均允许执行器继续后续动作，不据此宣称整个飞行任务完成。

### 失败处理与预算

节点按输入、前项引用结构、忙状态、文件读取核对、检测的顺序检查，首个失败决定错误。通过忙状态检查后，从启动检测子进程前开始，以本地单调时间计算 5 秒预算，覆盖子进程启动、文件读取核对、解码和检测；到期及之后不接受成功结果。到期终止并回收子进程，不继续后台推理；完成回收前仍保持忙状态，不排队、不自动重试。

5 秒是本项目已确认的调用预算，不是实测性能结论或硬实时保证。进程终止与回收仍可能受操作系统影响；不能安全回收时保持不可用并记录错误，由操作员停止服务，不累积子进程。沿用执行器外层超时，不修改全局飞行动作预算。V1 无取消协议，客户端超时不表示已取消服务端；序列仍按现有失败路径停止。

失败时 `success=false`，`error_code` 非空、`message` 说明原因；媒体引用、`tool`、`detections`、`detection_cnt` 均为 null，`target_class` 仅在输入校验成功时为 `person`。不以空数组代表失败，不返回部分检测结果。

| `error_code` | 条件 |
|---|---|
| `INVALID_INPUT` | JSON、对象字段或目标类别不符合请求要求 |
| `INVALID_PREV_OUTPUT` | 前项不是有效的拍照成功引用，或引用格式错误 |
| `BUSY` | 前一次检测仍在处理或回收 |
| `MEDIA_INVALID` | 路径越界、文件缺失/不可读、元数据不对应、哈希不符或图片格式/尺寸不符合要求 |
| `DETECTOR_UNAVAILABLE` | 启动后检测子进程无法启动或工具无法初始化；启动前缺依赖按上文直接拒绝发布服务 |
| `DETECTION_TIMEOUT` | 子进程未在 5 秒预算内返回完整有效结果 |
| `DETECTION_FAILED` | 检测器抛出异常、运行中异常退出或返回无效结果 |
| `SERVICE_ERROR` | 未归入上述条件的服务内部异常 |

服务进程未运行或 ROS 服务不可达时，没有服务端响应；执行器沿用 `ATOMIC_ACTION_UNAVAILABLE` 等既有错误，不能伪造检测结果。检测失败会阻止后续序列动作，包括序列尾部返航；受控试验由操作员按既有手册处置，不在本服务增加飞行恢复逻辑。

### 文件访问与隐私

入口为 `ros2 run autonomous_flight_agent inspect_image_server --photo-root <照片根目录>`，默认使用启动目录下的 `artifacts/photos`。启动时解析为绝对路径并检查目录存在、可读取；它必须对应拍照服务的 `--output-dir`。节点只读照片及元数据，不修改或上传原图，不从请求接受任意外部图片路径。

### 观测与结果保存

服务日志记录调用是否成功、核对通过的 `photo_id`、工具版本、耗时及失败码；核对失败的引用不能记作已验证图片。验收须保留实际检测响应和原始图片。检测服务本身不写结果文件；持久保存和终端交付由 [T04d](rosllm_services.md#结果交付)定义。

### 验收要求

正式服务须实际读取并核对前项照片，调用真实检测器，保留请求、响应、原图、哈希、框与工具版本。空列表须与检测故障区分。

边界验证包括非法类别、无效前项引用、路径越界、坏图、元数据或哈希不符、工具不可用、预算超时及并发拒绝。故障注入与真实检测证据分别记录；失败时执行器停止后续动作并保留此前输出。

Agent 串联验证须证明实际消费本轮照片；完整任务验收还须核对观察范围、人员归属及返航状态，服务直调不能代替这些证据。已有验证范围见 [M6 交接索引](../plans/M6.md#t07b-唯一交接索引2026-11-19)。

### 风险

已实现正常调用与预算控制，固定飞行视角、空场景及故障验证范围见 [M6 T07b 交接](../plans/M6.md#t07b-唯一交接索引2026-11-19)，不据此推断一般识别准确率。该工具未检出不能证明现场不存在目标。

## resolve_poi

状态：地图模块与 Agent 分开，接口未变。默认空目录及显式校园目录已接入；真实目录服务命中与正式有人入口的替身范围见 [U02a2b](../plans/M7.md#u02a2b-校园真实目录接线2026-12-03)。[同输入真实复验](../plans/M7.md#u02a2c-同输入真实复验通过2026-12-03)已取得该单建筑的真实模型查询命中与结果落盘证据；地图标记和续轮另行验收。

### 功能定义

给定地名，返回有来源的地点候选，区分唯一、多候选、未找到和查询故障，为后续地图标记与补充信息提供实际结果。

### 约束

复用 `AtomicAction.srv`，不改 ROS 消息、飞行接口或 Gate。查询只读数据，不移动飞机，不选择飞行高度、视点或航线；地点代表点不自动成为 `goto` 目标。

### 数据范围

操作员在启动前选择小型、冻结的本地目录。当前目录及各自来源以[地点目录说明](../map/config/README.md)为准；只纳入已取得来源和同一建筑对应证据的条目。名称和地域有限，不代表完整 OSM 数据或任意地名解析能力。

### 名称匹配规则

运行时只查询本地目录。`matching_version=2`：名称先做 NFKC、空白合并和 casefold；来源原名、去掉末尾括号编号的名称及括号内简称可明确命中。已知区域上下文可从名称前后剥离；可另传 `area`，未知区域返回 NOT_FOUND。项目维护的中文检索词放在 `search_aliases`，与来源名称 `names` 分开。中文检索词、部分名称和近似拼写只产生待确认候选，即使只有一个也返回 AMBIGUOUS；不自动选点。不同标识全部保留，不取第一项。用户确认候选后，模型可用结果里的 `place_id` 再查，不要求用户输入内部 ID 或目录全名。不能从模型输出补造地点或坐标。

已接入调用链（安装入口，默认空目录或显式选择的目录）：

```text
[正式启动入口] --操作员配置的目录路径--> [ResolvePoiServer]
[本地地点目录] --经过校验的地点记录与来源清单--> [ResolvePoiServer]
[SequenceExecutor] --AtomicActionRequest(input=地名, prev_output=前项原文)--> [ResolvePoiServer]
[ResolvePoiServer] --AtomicActionResponse(success, output=查询结果 JSON)--> [SequenceExecutor]
```

### 对象职责与依赖

按 2026-12-02 用户要求，地图查询独立放在根目录 `map/`，不放进 Agent 或飞行适配模块。`map.components.catalog` 负责加载和查询；`map.adapters.ros2.resolve_poi_node` 负责 ROS 接入，入口创建并持有 `ResolvePoiServer` 及只读目录。正式 `start_baylands_task.sh` 装配服务进程，Agent 仅维护动作说明与注册，执行器通过服务调用，不导入地图实现。

目录使用 JSON，解析与名称归一化使用 Python 标准库，不新增第三方依赖或运行时网络请求。启动时完整校验文件、版本、哈希、标识唯一性、名称、坐标与来源引用；失败非零退出且不发布服务。启动后目录保持不变，替换目录须重启服务。

### 数据来源与许可

非空目录采用 OSM 原始对象的小范围冻结摘录，并保存下载 URL、获取时间 UTC、原始文件 SHA-256、OSM 对象类型/ID/版本及原始名称、坐标标签。校园摘录范围、对象、原文件哈希与代表点生成方法见[目录来源](../map/config/README.md#校园来源)。

目录及其来源清单保存在 `map/config/`，与仿真模型来源分开。顶层字段为 `schema_version=1`、`matching_version=2`、`area_names`（本目录区域的检索名称）、`bounds`、`sources`、`places`；同名 `.sha256` 文件保存目录原始字节的 SHA-256。`bounds` 使用 `south/north/west/east` 的 WGS84 度数；仅空目录允许 null。每个来源记录 `source_url`、`fetched_at`（UTC）、原始文件 `sha256`；地点记录通过 `source_index` 引用来源，保存公开候选字段及原始名称/有据别名数组 `names`、项目维护的检索词 `search_aliases`，不保存派生的 `matched_names`。目录标识采用内容哈希，不复用任务 ID。

默认 `places.json` 保持空目录，`bounds=null`、`sources=[]`、`places=[]`；校园服务须显式选择非空目录，不替换原场景默认值。非空条目的证据由 U01a1 核对，仿真模型许可不替代 OSM 数据许可。

OSM 数据须保留 `© OpenStreetMap contributors`、[版权说明](https://www.openstreetmap.org/copyright)及 [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)链接；分发目录须按适用许可处理。终端查询结果和后续 UI 展示均保留署名及许可链接。场景核对资料另记来源，不把仿真网格当作 OSM 实测。

### 请求与响应

服务名为 `resolve_poi`。`input` 为单个 JSON 对象，`query` 与 `place_id` 必须二选一；可带可选的 `area`。例如 `{"query":"University Hall","area":"Purdue"}` 或 `{"place_id":"osm:way:158307901"}`。各文本归一化后为 1–80 字符；拒绝未知字段、空值和同时传两个选择字段。`prev_output` 不参与查询，不能从中读取路径、地点或授权。目录路径、数据源、坐标和预算均不由模型指定。

`output` 始终是 JSON 对象文本，不允许 NaN/Infinity；所有字段均存在：

| 字段 | 类型 | 语义 |
|---|---|---|
| `schema_version`, `source` | integer, string | 固定为 `1`、`resolve_poi_server` |
| `query` | string 或 null | 有效请求的原始地名文本；按 ID 查询或输入无效时 null |
| `matching_version` | integer | 固定 2，区分旧的全名匹配 |
| `requested_place_id`, `area` | string 或 null | 有效请求中的 ID 与区域；未提供或输入无效时 null |
| `status` | string | `UNIQUE`、`AMBIGUOUS`、`NOT_FOUND`、`ERROR` |
| `catalog_sha256` | string 或 null | 实际加载目录的内容哈希；尚未取得时 null |
| `attribution`, `license_url` | string | OSM 署名及 ODbL 链接，内容见上节 |
| `candidates` | object 数组 | 成功完成检索时的全部匹配项，按 `place_id` 排序；未找到或故障时 `[]` |
| `candidate_cnt` | integer | 等于 `candidates` 长度 |
| `error_code` | string 或 null | 查询故障时非空，其余 null |
| `message` | string | 面向人的说明，程序不解析该字段 |

每个候选包含以下字段，不用 Nominatim 内部 `place_id` 作为持久身份：

| 字段 | 类型 | 语义 |
|---|---|---|
| `place_id` | string | `osm:<node/way/relation>:<十进制 ID>`；对象修改或重建仍须结合版本与目录哈希核对 |
| `name`, `matched_names` | string, string 数组 | 来源中的显示名称、命中的来源名称或项目检索词 |
| `match_method` | string | `place_id`、`name`、`short_name` 为明确命中；`search_alias`、`partial`、`similar` 需用户确认 |
| `osm_version`, `source_url` | integer, string | 原始对象版本及可追溯的对象 URL |
| `latitude_deg`, `longitude_deg` | number | WGS84 有限数；纬度 [-90,90]、经度 [-180,180]，分别命名，不用无标签二元数组 |
| `position_basis` | string | `osm_node` 或 `osm_geometry_representative_point`；后一种须在目录来源中记录生成方法 |
| `building_height_m`, `roof_geometry` | null | 本版不提供这两项，一律 null；不按楼层猜楼高，不把代表点或外包框当楼顶轮廓 |

way/relation 的代表点须由可追溯的原始几何生成并人工核对，不能拿任意节点冒充中心。它只用于地图地点标记，不保证位于屋顶或可安全接近。查询层不返回 NED、Home 相对高度或飞行授权；后续坐标转换仍需实际 PX4 参考和 Safety 检查，详细屋顶信息由 U03a1 另行评审。

### 失败处理

| 条件 | `success` | `status` | `error_code` |
|---|---|---|---|
| 恰好一个明确匹配候选 | true | `UNIQUE` | null |
| 多个明确匹配或至少一个待确认候选 | false | `AMBIGUOUS` | null |
| 目录内没有匹配 | false | `NOT_FOUND` | null |
| 输入格式、字段或名称长度无效 | false | `ERROR` | `INVALID_INPUT` |
| 检索超过 1 秒本地单调时间预算 | false | `ERROR` | `QUERY_TIMEOUT` |
| 运行中目录状态异常或内部异常 | false | `ERROR` | `SERVICE_ERROR` |

本地检索预算为 1 秒，从回调进入查询函数开始计算，截止时及之后不能返回成功；不重试、不转在线查询。目录启动失败或 ROS 服务不可达时没有业务响应，由执行器保留现有 `ATOMIC_ACTION_UNAVAILABLE` 等诊断，不伪造 `NOT_FOUND`。

`AMBIGUOUS` 和 `NOT_FOUND` 是业务结果，保留候选/空列表而非查询故障；外层 `success=false` 使现有执行器停止后续动作，并按[结果交付](rosllm_services.md#结果交付)保留原始结果。主程序将这两种正常查询结果交回模型，由模型提问或解释目录范围；仍不得执行本组剩余动作。查询故障 ERROR、不可用或超时仍结束目标，不作恢复。`UNIQUE` 只表示该目录按当前匹配规则返回一个对象，不证明现实中唯一、已对应仿真建筑或任务完成。当前执行器不会校验后续飞行参数是否来自候选，因此不能把本契约当作运行时防错或飞行安全保证。

### 文件访问与隐私

路径仅由操作员配置，服务只读启动时校验的本地数据，不上传用户任务或地名。目录不包含人员布局、检测答案或测试预期；地图导航信息与人员真值分开。

### 观测与保存

服务日志记录目录哈希、查询状态、候选数量、耗时及故障码。原始响应复用[正式步骤结果](rosllm_services.md#结果交付)保存，不另建查询结果仓库。日志和结果中的目录哈希、OSM 标识及版本用于复现来源，不能仅保存模型重述的地点名称。

### 验收要求

已有执行器和地图测试不构成地名查询证据。查询实现须补充以下验证。

边界验证应发现：同名误选首项、不同类型同数字 ID 冲突、未命中被伪造坐标、坏目录被当空目录、无依据别名和楼高，以及超时后误报成功。多候选/未找到/故障后验证零后续派发，复用现有执行器测试装配，不重复实现判断器。正式入口须有真实模型选择查询、服务读取实际来源数据和原始响应落盘的证据；构造同名/坏数据时标明替身范围。UI 标记及续轮的验收分别由 M7 U02a3/U02b1 负责，不计作查询工具自身已经提供的能力。

### 风险

本地目录可能漏收地点，故 `NOT_FOUND` 仅指当前目录；严格名称匹配不保证中文译名可用。数据许可不证明地图与仿真几何对齐。校园目录仅覆盖已核对的单栋建筑，其他条目须另行核对来源、标识及配准；真实模型选工具、地图标记及完整任务仍按 M7 后续批次验收。

## 提问和回答

用户已选择由模型直接返回 WAIT_USER，在 message 中自行生成问题；不新增 ask_for_information 工具或 ROS 服务，不加入工具注册表。终端等待、问题与回答关联和恢复规则统一见[Agent 控制契约](agent_decision.md)。

本次名称检索修订原因：让用户使用常用名称而非目录键；影响地图输入、候选语义和正常查询的续轮。回滚须一并恢复目录 matching_version、工具说明、主循环与 UI 的候选处理；不保留旧匹配格式分支。


## 地理目标导航（2026-12-05 修订）

原因：地图输出 WGS84，经纬度转换曾由模型自行计算，真实试跑产生厘米级错误目标。公开 `goto` 改为只接受 `latitude_deg`、`longitude_deg`、`altitude_m`、`acceptance_radius_m`；前两项为有效有限经纬度，后两项为有限正米数。拒绝旧公开 north_m/east_m 格式，不保留兼容分支；底层 Skill/Gate/Offboard 继续使用米制 NED。

`WorldState.local_position_reference` 由 PX4 VehicleLocalPosition 的有效 ref_lat/ref_lon/ref_alt/ref_timestamp 和 xy_reset_counter 生成；未知或无效为 null，不能用 Gazebo 原点或 Home 替代。导航投影采用冻结 PX4 MapProjection 的球面等距方位投影，半径 6371000 米；导航函数由飞行动作服务在 Gate 取得的同一状态快照上调用，输出局部 north/east，altitude_m 沿用现有局部正高度约定，不是 AMSL。

调用流：Agent --经纬度及高度目标--> goto 服务；goto 服务 --可信状态上的导航参数解析函数--> Gate；Gate --同一状态快照--> 导航函数；导航函数 --米制 NED 参数--> Gate；Gate --原有安全审批后的米制命令--> 飞行后端。地图不导入飞行器状态，Agent 不执行投影公式。

响应仍使用原飞行动作字段，并增加 navigation：非 goto 或未完成转换时为 null；转换后包含 requested_target、local_target、reference、state_id，便于核对原请求和实际米制目标。输入无效、参考原点不可用分别报 INVALID_INPUT、LOCAL_REFERENCE_UNAVAILABLE，零派发。状态过期继续由原 Safety 拒绝；执行前或执行期间参考原点/重置计数变化，报 LOCAL_REFERENCE_CHANGED，不能沿用旧局部航点；已在 Offboard 时使用原交还 Auto Loiter 的机制；参考变化已使旧目标失效，交还拒绝或异常也停止发送旧目标流，由 PX4 原生 Offboard 丢失机制处理，不新增自动返航。

回滚须同时恢复公开 goto 参数契约、工具说明、转换接线与测试；新参考信息可以随同撤回。已有 12 次决策额度、费用保护、整组确认与飞行限制不变。
