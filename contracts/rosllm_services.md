# ROS-LLM 服务契约

本文件按服务组织 ROS 2 请求、响应与跨节点调用语义。可构建字段以 [rosllm_srvs/srv](../communication/rosllm_srvs/srv/) 为准；工具功能、业务 JSON 和具体工具到服务的映射统一见[工具契约](tools_contract.md)。

主链装配与总体调用顺序见 [SPEC_DEV](../SPEC_DEV.md#4-ros-llm-对齐的目标调用链)。四种接口均已生成并被当前节点使用；接口类型存在不代表所有拟议工具已接入。

| 服务类型 | 主链服务名或使用方式 | 作用 |
|---|---|---|
| `Observation` | `get_observation`、`get_camera_observation` | 分别获取飞行状态和相机参数观察 |
| `LLM` | `call_llm` | 提交 prompt，返回模型文本与调用信息 |
| `ExecuteBehavior` | `execute_behavior` | 执行一个行为序列，返回逐项结果 |
| `AtomicAction` | 具体服务名见工具契约的映射表 | 调用单个工具 |

## Observation

接口：[Observation.srv](../communication/rosllm_srvs/srv/Observation.srv)。提供方为 `observation_manager_node`，`RosEnv` 调用 `get_observation`。

| 方向 | 字段 | 类型 | 语义 |
|---|---|---|---|
| 请求 | 无 | — | 获取一次观察 |
| 响应 | `success` | bool | 是否取得有效观察 |
| 响应 | `observation` | string | 成功时为文本观察，失败时为空 |
| 响应 | `source` | string | 观察来源，不能把固定文本冒充真实状态 |
| 响应 | `message` | string | 结果说明；失败时提供原因 |

当前真实来源为 `px4_world_state_adapter`；观察节点从 WorldState 构造文本，Agent 不直接消费 PX4 Topic。成功响应不等于 Safety 批准，飞行动作仍须重新执行既有安全检查。

本服务不传图像或工具历史，不创建 `rosllm_msgs/Observation[]`。来源读取异常时返回 `success=false`，不能用旧的成功文本补位；主链不会因观察失败而获得派发权限。

### get_camera_observation：读取当前相机参数

复用 Observation 类型，由 CapturePhotoServer 提供，RosAgent 在有效飞行观察后、构造模型请求前读取；不是原子动作，不加入可执行工具名单，不触发拍照、位置读取或文件保存。没有该服务、超时或参数不可用时，相机信息保持 unknown，不用默认标定或历史照片补位，也不改变原飞行观察的成功状态。

success=true 的 observation 是 JSON：camera_info 为 /camera/camera_info 的原始 CameraInfo 字段（另带 source_topic），包括分辨率、K/D/R/P、畸变模型、时间戳、frame_id、binning 和 ROI；image_stamp_ns 为对应 Image 的时间戳；mounting_transform=null、frame_convention=unverified，明确未取得机体到相机外参，不能仅凭 frame_id 推断光轴朝向。

只从现有帧缓存读取与图像时间、尺寸及 frame_id 一致且通过既有 valid_frame 检查的参数；沿用最近 0.5 秒的接收和仿真时间差、持续前进的时钟及回退锁定。它返回当前可用快照，不要求请求之后的新图像，不代替拍照的新鲜度条件。失败 observation 为空，message 为已有 CLOCK_UNAVAILABLE、CLOCK_RESET 或 FRAME_TIMEOUT。成功表示消息对应且数字有效，不保证物理标定准确、屋顶可见或检测有效。

RosAgent 在 prompt 单独写 CameraParameters，包含 available、source、message 和可用时的 parameters。服务发现等待最多 0.1 秒、响应最多 1 秒；原始参数进入实际 LLM Trace，不新增动作或审批来源。字段定义以此处为准，地图的楼高和屋顶字段继续为 null。

## LLM

接口：[LLM.srv](../communication/rosllm_srvs/srv/LLM.srv)。提供方为 `llm_node`，`RosAgent` 调用 `call_llm`。

| 方向 | 字段 | 类型 | 语义 |
|---|---|---|---|
| 请求 | `prompt` | string | 本轮完整模型输入文本 |
| 响应 | `success` | bool | 是否取得服务认可的模型响应 |
| 响应 | `response` | string | 成功时为模型原文，失败时为空 |
| 响应 | `info` | string | 调用来源和诊断，不能当作动作或执行结果 |

HTTP、网络、预算、截断或无效响应等失败均不得成为可派发行为。服务成功只说明取得模型文本，行为仍须经过 Agent 提取和执行器校验。

当前真实调用的 `info` 是 JSON 文本，含 `source`、`error_code` 及已取得的调用信息；显式固定模式使用标明 `MX_FIXED_BEHAVIOR` 的文本。读取方不能假定所有模式都返回同一 JSON 结构。服务不传请求编号，不把调用成功等同于任务成功。

## ExecuteBehavior

接口：[ExecuteBehavior.srv](../communication/rosllm_srvs/srv/ExecuteBehavior.srv)。提供方为 `SequenceExecutor`，`RosEnv.step()` 调用 `execute_behavior`。

| 方向 | 字段 | 类型 | 语义 |
|---|---|---|---|
| 请求 | `behavior` | string | JSON Lines 动作序列文本 |
| 响应 | `success` | bool | 序列是否全部执行成功 |
| 响应 | `message` | string | 结果封装，格式见下方结果交付 |
| 响应 | `info` | int32 | 当前执行器信息标志，不能作为 Safety 决策或任务终态 |

### 序列输入与派发

每个非空行必须是仅含 `name`、`input` 的 JSON 对象，两者均为字符串；`name` 必须在共享白名单中。`input` 字符串内部的业务 JSON 由具体工具校验。请求不得包含空序列，最多 16 项；全序列预校验通过后才派发第一项。

例如以下单项只展示编码方式，不规定业务任务的动作顺序：

```json
{"name":"capture_photo","input":"{}"}
```

执行器逐项调用工具，把紧邻前项的原始 `output` 交给下一项 `prev_output`，首项为空字符串。不解析工具业务结果，不按业务轮号分支；工具失败、调用异常或超时即停止，未调用项不生成结果记录。

### 信息标志与调用预算

| 当前 `info` | 条件 |
|---|---|
| `-1` | 序列格式、字段、动作名或项数校验失败，未派发 |
| `-2` | 目标原子动作服务不可用 |
| `-6` | 调用异常或等待响应超时 |
| `0` | 全部成功，或工具明确返回失败；必须结合 `success` 和步骤结果区分 |

执行器默认每项服务发现和响应等待各 150 秒。`inspect_target` 的响应等待至少 480 秒，覆盖最多八轮拍摄和模型调用。`action_timeout_s` 可在创建执行器时配置，模型工具参数不能覆盖。有人入口按最多 16 项和当前模式的最长单项响应计算整序列等待时间，另留 5 秒。主模型调用等待为 35 秒，服务发现与响应等待分别计时。

### 结果交付

`message` 为 JSON 对象文本，字段为 `schema_version=1`、`summary`（面向人的摘要）及 `steps`（按派发顺序排列的数组）。有人入口负责解析并显示 `summary`；读取方须解析封装，不将 JSON 整段冒充摘要。

每个 `steps` 项包含 `index`（从 1 开始的动作序号）、`name`、`success`（boolean 或 null）、`output`（原始响应字符串或 null）、`error`（执行器错误字符串或 null）。收到动作响应时原样保存 `output` 和 `success`；服务不可用、调用异常或响应超时时两者为 null，`error` 记录原有诊断，不能将未知执行状态报告为服务明确拒绝。解析失败时 `steps=[]`；尚未调用的后续动作不生成记录。

`SequenceExecutor` 在每次行为回调中创建并持有独立的步骤列表，所有结束路径均返回该列表，包括失败前已完成的步骤；不持有跨请求结果，不解析或改写业务输出。照片引用和检测结论依靠原始输出中的 `photo_id` 关联，序号区分同一服务的重复调用；继续原样传递 `prev_output`。

`RosEnv` 持有结果目录，默认是启动目录下的 `artifacts/behavior_results`，由有人入口的 ROS 参数 `behavior_result_dir` 配置并解析为绝对路径。收到有效响应后、重新获取观察前，用独立 UUID 文件名以排他创建方式保存一份 UTF-8 JSON：`schema_version=1`、`success`、`info`、`summary`、`steps`。关闭文件后才在终端报告绝对路径；不覆盖旧文件。原图和元数据仍位于拍照服务的正式目录，不复制图片，不建立媒体平台。

终端显示每次采集/检测的动作序号及原始输出，保留图片绝对路径、检测结论和失败信息；同时显示完整结果文件位置。文件本身保存全部已返回的动作输出，因此尾部返航响应不会覆盖先前视觉结果。检测框和图片内容不由 LLM 重新生成。

### 交付失败

结果保存失败须单独报告 `BEHAVIOR_RESULT_SAVE_FAILED`，不能声称产物已交付；仍显示已收到的逐项结果，随后按原流程重新观察。不重试动作、不改变已发生的执行事实，不将写盘失败映射为 Safety 拒绝。写入中失败时尽力清理本次不完整文件，清理失败显示残留路径且不将其报告为有效产物。

响应无法解析或版本/结构无效时明确报告 `INVALID_BEHAVIOR_RESULT` 并显示原始诊断，不生成有效结果文件，不重新派发。`success` 仍仅表示序列执行结果；任务验证继续报告 `INCONCLUSIVE`。下一次人工规划使用执行反馈的规则见[人工轮间反馈](../SPEC_DEV.md#人工轮间反馈)；本接口不提供自动续轮或飞行恢复。

## AtomicAction

接口：[AtomicAction.srv](../communication/rosllm_srvs/srv/AtomicAction.srv)。调用方为 `SequenceExecutor`，服务提供方由具体工具决定。

| 方向 | 字段 | 类型 | 语义 |
|---|---|---|---|
| 请求 | `input` | string | 当前工具的业务参数 JSON 对象文本 |
| 请求 | `prev_output` | string | 紧邻前项的原始输出文本；首项为空字符串 |
| 响应 | `success` | bool | 是否满足该工具定义的成功条件 |
| 响应 | `output` | string | 原始业务结果 JSON，工具明确失败时同样保留 |

服务名在创建客户端时选择，不属于请求字段。工具列表、服务映射、各 JSON 字段和业务失败码只在[统一工具契约](tools_contract.md#ros-service-映射)定义；查询结果、媒体引用与飞行凭证不能互换。

客户端发现失败、异常或超时时可能没有 `AtomicAction.Response`；执行器必须按未知响应记录，不能伪造服务端明确拒绝。现有协议没有取消请求或任务恢复指令，客户端超时不能证明服务端已取消。物理动作的放行仍由 Safety Gate 决定。

## Agent 控制协议

[Agent 轮次控制契约](agent_decision.md)已接入统一模型回复与终端整组确认，不改变以上服务字段。LLM.response 承载模型决策文本；只有其中的动作被编码为既有 ExecuteBehavior.behavior，控制对象不会发给执行器或原子动作服务。

## 兼容性与证据

四种服务的字段、服务名和跨节点语义须与调用方及提供方同步维护。上游基线见 [SPEC 源码映射](../SPEC_DEV.md#12-源码证据与一一映射)，以固定版本进行核对。

接口构建和装配证据见 [MX](../plans/MX.md)，逐项交付证据见 [M6 T04d](../plans/M6.md#t04d-结果交付实施2026-11-18)。工具的真实业务效果及验证边界见工具契约所链接的阶段记录，ROS 调用连通不代表完整任务通过。
