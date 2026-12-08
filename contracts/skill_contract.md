# Flight Skill Contract

状态：飞行 Backend 内部契约；公开工具功能与接口统一见 [工具定义](tools_contract.md)。

## 边界

本文件定义批准命令、Backend 执行结果及兼容要求。公开飞行动作清单、功能、参数与完成条件统一见[飞行动作服务契约](tools_contract.md#飞行动作)。

业务模块不得导入 ROS 2 或 PX4 Message Class。Mock Backend 和 PX4 Backend
都通过相同的 `FlightExecutionBackendProtocol` 与业务模块通信。

## 参数

参数和坐标约定统一见[公开请求](tools_contract.md#请求)。内部强类型模型的可执行定义见 [skill_model.py](../vehicle/contracts/skill_model.py)。公开 goto 使用地理目标，内部 `GoToArgs` 仍是米制 NED；导航转换与参考绑定见[导航契约](tools_contract.md#地理目标导航2026-12-05-修订)。内部 `HoldArgs` 仍保留持续到取消的历史语义，公开服务限制见工具定义；两者不能混用。Geofence、Authority 与当前状态审批由 Safety 负责。

## 已批准命令

`FlightExecutionBackendProtocol.execute()` 只接收 `ApprovedSkillCommand`，其中包含：

```text
execution_id
proposal_id
decision_id
skill_name
强类型 arguments
timeout_s
approved_state_id
navigation_reference（地理导航命令绑定的局部参考，其他命令可为空）
```

M3 调试脚本可直接构造该命令；这条显式调试路径不证明 Safety Gate 已覆盖所有执行入口。
受控入口由 Gate 创建命令，身份生成顺序见 [Safety 契约](safety_contract.md#safety-decision)。
`AtomicActionProposal` 不得越过 Gate 直接交给 Backend。当前已接入服务范围见 [SPEC_DEV](../SPEC_DEV.md#2-当前实现基线)。

Backend 的 `cancel(execution_id)` 使用已分配的执行 ID 定位在途命令；MX-4 飞行动作服务不暴露取消接口。

## 执行结果

终态只能是：

```text
SUCCEEDED
FAILED
TIMED_OUT
CANCELLED
REJECTED_BY_PX4
```

非成功结果必须提供稳定的 `failure_code`，成功结果不得携带失败码。开始与结束时间
必须带时区，并且结束时间不能早于开始时间。

公开动作的完成判定与 ACK 边界统一见[功能定义](tools_contract.md#功能定义)。本节规定内部返回结果的结构，不另设独立 Verifier。

## 超时与取消

- 每条命令都必须具有正数 Timeout。
- 超时返回 `TIMED_OUT` 和稳定失败码。
- 取消操作通过 `execution_id` 指定在途任务。
- Backend 必须保证重复取消不会产生额外副作用。
- 在途任务成功取消后，以 `CANCELLED` 终止。
- 通信链路失效时，PX4 原生 Failsafe 仍具有最终控制权。

## Registry

Registry 暴露描述、参数 JSON Schema、所需状态元数据、Authority 元数据和默认
Timeout。`required_state` 只是供 M4 使用的声明式元数据，本身不会批准命令，也不能
替代 Safety Check。

## 兼容性规则

`MockFlightExecutionBackend` 和 `Px4Ros2FlightExecutionBackend` 必须同时满足
`FlightExecutionBackendProtocol`，且切换
Backend 实现时不得修改 Skill、Safety 或 Agent 业务代码。
