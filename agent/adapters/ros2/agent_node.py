'''Human-driven ROS-LLM entrypoint for observation and behavior execution.'''

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import rclpy
import yaml
from ament_index_python.packages import get_package_share_directory
from rclpy.client import Client
from rclpy.node import Node
from rosllm_srvs.srv import LLM, ExecuteBehavior, Observation

from agent.components.behavior_parser import ENABLED_ACTIONS, AgentDecision, extract_behavior, extract_decision
from agent.components.prompt_builder import build_prompt
from agent.components.result_delivery import deliver_result
from behavior_executor.components.registry import INSPECT_TARGET_RESPONSE_TIMEOUT_S, get_atomic_action_spec
from tracing import TraceRecorder

_SERVICE_TIMEOUT_S = 5.0
_LLM_RESPONSE_TIMEOUT_S = 35.0
# 每项服务发现 150 秒，云台模式还需为多轮检查的响应预留时间。
_ACTION_RESPONSE_TIMEOUT_S = INSPECT_TARGET_RESPONSE_TIMEOUT_S if 'inspect_target' in ENABLED_ACTIONS else 150.0
_BEHAVIOR_TIMEOUT_S = 16 * (150.0 + _ACTION_RESPONSE_TIMEOUT_S) + _SERVICE_TIMEOUT_S


def _call_service(
    node: Node, client: Client, request: Any, timeout_s: float = _SERVICE_TIMEOUT_S,
    *, discovery_timeout_s: float | None = None,
) -> Any:
    '''分别限制服务发现和响应等待；未指定发现预算时保持原行为。'''

    if not client.wait_for_service(
        timeout_sec=timeout_s if discovery_timeout_s is None else discovery_timeout_s,
    ):
        raise RuntimeError(f'SERVICE_UNAVAILABLE: {client.srv_name}')
    future = client.call_async(request)
    rclpy.spin_until_future_complete(node, future, timeout_sec=timeout_s)
    if not future.done() or future.result() is None:
        raise RuntimeError(f'SERVICE_CALL_FAILED: {client.srv_name}')
    return future.result()


class RosEnv:
    '''Own observation and behavior service access and the action library.'''

    def __init__(self, node: Node, recorder: TraceRecorder) -> None:
        '''持有观察/执行客户端、Trace 和独立结果目录。'''
        self._node = node
        self._recorder = recorder
        self._result_dir = Path(str(node.declare_parameter(
            'behavior_result_dir', 'artifacts/behavior_results',
        ).value)).resolve()
        self._observation_client = node.create_client(Observation, 'get_observation')
        self._behavior_client = node.create_client(ExecuteBehavior, 'execute_behavior')

    def get_obs(self) -> Observation.Response:
        '''取得并记录观察，同时向操作者显示状态或获取失败原因。'''

        response = cast(
            Observation.Response,
            _call_service(self._node, self._observation_client, Observation.Request()),
        )
        try:
            self._recorder.record_observation(
                success=response.success, observation=response.observation,
                source=response.source, message=response.message,
            )
        except OSError as error:
            raise OSError(f'OBSERVATION_TRACE_WRITE_FAILED: {error}') from error
        if response.success:
            self._node.get_logger().info(
                f'当前观察（来源：{response.source}）：\n{response.observation}'
            )
        else:
            self._node.get_logger().warning(
                f'观察获取失败（来源：{response.source}）：{response.message}'
            )
        return response

    def get_atomic_action_library(self) -> str:
        '''从共享白名单生成说明，区分飞行审批结果与拍照保存结果。'''

        config_path = Path(get_package_share_directory('autonomous_flight_agent')) / 'config' / 'atomic_action_library.yaml'
        config = yaml.safe_load(config_path.read_text(encoding='utf-8'))
        if not isinstance(config, dict) or not isinstance(config.get('skills'), list):
            raise TypeError('INVALID_ATOMIC_ACTION_LIBRARY')
        descriptions = [
            (
                'All actions: type=ROS2 service (rosllm_srvs/srv/AtomicAction). '
                'input is a JSON object encoded as a string; RequestedToolDetails supplies each input_schema on request. '
                'All distances/altitudes/radii are in metres, duration_s in seconds. '
                'goto takes WGS84 latitude_deg/longitude_deg directly from map results; navigation converts to PX4 local metres. altitude_m is positive local height, not AMSL. '
                'Only business arguments are allowed; no safety limits, authority, IDs or timeout. '
                'prev_output carries the preceding action output unchanged; '
                'flight services do not interpret it as arguments or authorization. '
                'V1 has no cancellation protocol.'
            ),
            (
                'All actions output: AtomicAction.Response(success: bool, output: JSON string). '
                'Flight actions only (takeoff, goto, hold, rtl, land) output fields: '
                'source (flight_atomic_action_server), '
                'proposal_id/decision_id/execution_id (string or null), reason_codes (string array), '
                'execution_status/failure_code/error_code (string or null), '
                'verification (INCONCLUSIVE), navigation (goto requested_target/local_target/reference/state_id, otherwise null). Unproduced fields are null; reason_codes may be empty. '
                'success=true requires Safety APPROVE and execution SUCCEEDED; '
                'false reports rejection, failure or service error. '
                'INCONCLUSIVE is not verified task success.'
            ),
        ]
        configured = [name for name in config['skills'] if name in ENABLED_ACTIONS]
        for name in configured:
            spec = get_atomic_action_spec(name)
            summary = spec.description.split('。', 1)[0]
            if name == 'goto':
                summary = summary.split('；', 1)[0]
            descriptions.append(f'{spec.name}: {summary}。')
        return '\n'.join(descriptions)

    def step(self, behavior: str) -> tuple[Observation.Response, float, bool, dict[str, object]]:
        '''执行行为并展示原始诊断，随后更新观察；执行成功不等于任务已验证。'''

        result = cast(
            ExecuteBehavior.Response,
            _call_service(
                self._node,
                self._behavior_client,
                ExecuteBehavior.Request(behavior=behavior),
                timeout_s=_BEHAVIOR_TIMEOUT_S,
            ),
        )
        status = '动作序列执行成功' if result.success else '动作序列执行失败或被拒绝'
        report = self._deliver_result(result, status)
        self._node.get_logger().info('任务验证：INCONCLUSIVE（未完成独立任务验证）')
        obs = self.get_obs()
        return obs, (-0.5 if result.success else -1.0), False, {'execution_result': report}

    def _deliver_result(self, result: ExecuteBehavior.Response, status: str) -> dict | None:
        '''将服务结果交给交付组件，并返回同一份已核对报告。'''
        return deliver_result(result.message, result.success, result.info, status, self._result_dir, self._node.get_logger())


class RosAgent:
    '''Combine human input and observation, then call the LLM service.'''

    def __init__(self, node: Node, action_library: str, recorder: TraceRecorder) -> None:
        self._node = node
        self._recorder = recorder
        self._action_library = action_library
        self._llm_client = node.create_client(LLM, 'call_llm')
        self._camera_client = node.create_client(Observation, 'get_camera_observation')

    def get_action(self, human: str, obs: Observation.Response, goal_history: list[dict[str, Any]] | None = None) -> LLM.Response:
        '''组合原目标、当前观察和单目标历史；观察失败时不调用模型。'''

        if not obs.success:
            return LLM.Response(success=False, response='', info='OBSERVATION_UNAVAILABLE')
        prompt = build_prompt(human, obs.observation, obs.source, self._action_library, goal_history, self._camera_parameters())
        response = cast(
            LLM.Response,
            _call_service(
                self._node, self._llm_client, LLM.Request(prompt=prompt),
                timeout_s=_LLM_RESPONSE_TIMEOUT_S, discovery_timeout_s=_SERVICE_TIMEOUT_S,
            ),
        )
        try:
            self._recorder.record_llm_response(
                prompt=prompt, success=response.success, response=response.response, info=response.info,
            )
        except OSError as error:
            raise OSError(f'LLM_TRACE_WRITE_FAILED: {error}') from error
        return response

    def _camera_parameters(self) -> dict[str, Any]:
        '''读取可选相机观察；不存在或失败时保持未知，不阻断既有规划。'''
        result: dict[str, Any] = {'available': False, 'source': 'get_camera_observation',
                                  'message': 'SERVICE_UNAVAILABLE'}
        try:
            if self._camera_client.wait_for_service(timeout_sec=0.1):
                response = _call_service(self._node, self._camera_client, Observation.Request(),
                                         timeout_s=1.0, discovery_timeout_s=0.0)
                result.update(source=response.source, message=response.message)
                if response.success:
                    parameters = json.loads(response.observation)
                    if not isinstance(parameters, dict):
                        raise ValueError('expected camera parameter object')
                    result.update(available=True, parameters=parameters)
        except (RuntimeError, ValueError) as error:
            result.update(available=False, message=str(error))
        return result

    @staticmethod
    def extract_behavior(result: LLM.Response) -> str:
        '''从统一模型回复提取 CONTINUE 动作列表。'''
        return extract_behavior(result.response)

    @staticmethod
    def extract_decision(result: LLM.Response) -> AgentDecision:
        '''检查统一模型控制回复，不自行执行或安排下一轮。'''
        return extract_decision(result.response)
