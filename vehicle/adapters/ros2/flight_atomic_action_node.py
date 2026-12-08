'''Safety-gated flight services for V1 controlled SITL; assumes operator authorization.'''

from __future__ import annotations

import asyncio
import json
from math import isfinite
from uuid import uuid4

from rclpy.node import Node
from rosllm_srvs.srv import AtomicAction

from safety.contracts.constraints import MissionConstraints
from safety.contracts.safety_model import SafetyDecisionType
from safety.workflows.execution_gate import SafetyExecutionGate
from vehicle.contracts.flight_execution_protocol import FlightExecutionBackendProtocol
from vehicle.contracts.skill_model import GoToGeographicArgs, SkillExecutionStatus, SkillName
from vehicle.components.navigation import NavigationError, project_target
from vehicle.contracts.world_state_model import WorldState


def _output() -> dict[str, object]:
    return {
        'source': 'flight_atomic_action_server',
        'proposal_id': None,
        'decision_id': None,
        'execution_id': None,
        'reason_codes': [],
        'execution_status': None,
        'failure_code': None,
        'error_code': None,
        'verification': 'INCONCLUSIVE',
        'navigation': None,
    }


class FlightAtomicActionServer(Node):
    '''持有五个飞行动作服务、固定限制及 Safety Gate。'''

    def __init__(
        self,
        constraints: MissionConstraints,
        backend: FlightExecutionBackendProtocol,
        gate: SafetyExecutionGate,
    ) -> None:
        '''创建串行处理的飞行动作服务。'''
        super().__init__('flight_atomic_action_server')
        self._constraints = constraints
        self._backend = backend
        self._gate = gate
        # 同一个默认互斥回调组串行处理所有动作服务。
        self.create_service(AtomicAction, 'hold', self.hold)
        self.create_service(AtomicAction, 'takeoff', self.takeoff)
        self.create_service(AtomicAction, 'goto', self.goto)
        self.create_service(AtomicAction, 'rtl', self.rtl)
        self.create_service(AtomicAction, 'land', self.land)

    def hold(
        self, request: AtomicAction.Request, response: AtomicAction.Response
    ) -> AtomicAction.Response:
        '''按 hold 服务名处理请求，禁止省略有限时长。'''
        return self._handle_action(SkillName.HOLD, request, response)

    def takeoff(
        self, request: AtomicAction.Request, response: AtomicAction.Response
    ) -> AtomicAction.Response:
        '''按 takeoff 服务名处理请求，参数交给 Gate 校验。'''
        return self._handle_action(SkillName.TAKEOFF, request, response)

    def goto(
        self, request: AtomicAction.Request, response: AtomicAction.Response
    ) -> AtomicAction.Response:
        '''接收经纬度目标，在 Gate 的可信快照中投影后再批准米制目标。'''
        return self._handle_action(SkillName.GOTO, request, response)

    def rtl(
        self, request: AtomicAction.Request, response: AtomicAction.Response
    ) -> AtomicAction.Response:
        '''按 rtl 服务名提交返航提案，由 Gate 检查空参数和 Home 条件。'''
        return self._handle_action(SkillName.RTL, request, response)

    def land(
        self, request: AtomicAction.Request, response: AtomicAction.Response
    ) -> AtomicAction.Response:
        '''按 land 服务名提交降落提案，参数和飞行状态交给 Gate 校验。'''
        return self._handle_action(SkillName.LAND, request, response)

    def _handle_action(
        self,
        skill_name: SkillName,
        request: AtomicAction.Request,
        response: AtomicAction.Response,
    ) -> AtomicAction.Response:
        '''解析 JSON 并进入 Gate；服务名决定 Skill，返回统一响应。'''

        output = _output()
        response.success = False
        try:
            arguments = json.loads(request.input)
        except (json.JSONDecodeError, TypeError):
            arguments = None
        if not isinstance(arguments, dict):
            output['error_code'] = 'INVALID_INPUT'
        else:
            duration = arguments.get('duration_s')
            if skill_name is SkillName.HOLD and (
                isinstance(duration, bool)
                or not isinstance(duration, (int, float))
                or not isfinite(duration)
                or duration <= 0
            ):
                output['error_code'] = 'INVALID_INPUT'
            else:
                proposal_id = f'proposal-{uuid4().hex}'
                output['proposal_id'] = proposal_id
                try:
                    response.success = asyncio.run(
                        self._submit_action(skill_name, arguments, proposal_id, output)
                    )
                except NavigationError as error:
                    output['error_code'] = str(error)
                except Exception as error:  # noqa: BLE001 - ROS response must report gate failures
                    self.get_logger().error(f'{skill_name.value} service failed: {error}')
                    output['error_code'] = 'SERVICE_ERROR'

        response.output = json.dumps(output, sort_keys=True)
        return response

    async def _submit_action(
        self,
        skill_name: SkillName,
        arguments: dict[str, object],
        proposal_id: str,
        output: dict[str, object],
    ) -> bool:
        '''提交指定动作提案；仅从执行结果获取 Gate 分配的执行 ID。'''
        resolved_arguments = arguments
        if skill_name is SkillName.GOTO:
            try:
                target = GoToGeographicArgs.model_validate(arguments)
            except ValueError as error:
                raise NavigationError('INVALID_INPUT') from error

            def resolve_navigation(state: WorldState) -> dict[str, object]:
                '''用与 Safety 审批相同的状态转换，并保存请求和参考原点。'''
                local_target = project_target(target, state).model_dump()
                output['navigation'] = {'requested_target': target.model_dump(),
                    'local_target': local_target, 'reference': state.local_position_reference.model_dump(),
                    'state_id': state.state_id}
                return local_target

            resolved_arguments = resolve_navigation
        decision, result = await self._gate.submit_action(
            skill_name, resolved_arguments, proposal_id, self._constraints)
        output['decision_id'] = decision.decision_id
        output['reason_codes'] = [code.value for code in decision.reason_codes]
        if result is not None:
            output['execution_id'] = result.execution_id
            output['execution_status'] = result.status.value
            output['failure_code'] = result.failure_code
        return (
            decision.decision is SafetyDecisionType.APPROVE
            and result is not None
            and result.status is SkillExecutionStatus.SUCCEEDED
        )
