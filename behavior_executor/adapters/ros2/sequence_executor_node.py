'''Execute a validated JSON Lines behavior through AtomicAction services.'''

from __future__ import annotations

from pathlib import Path

import yaml
from ament_index_python.packages import get_package_share_directory
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.node import Node
from rosllm_srvs.srv import AtomicAction, ExecuteBehavior

from behavior_executor.components.registry import ATOMIC_ACTION_REGISTRY, INSPECT_TARGET_RESPONSE_TIMEOUT_S
from behavior_executor.components.sequence_parser import parse_sequence
from behavior_executor.contracts.action_result import (
    ActionCallFailed,
    ActionResult,
    ActionUnavailable,
)
from behavior_executor.workflows.execute_sequence import execute_sequence

# 覆盖最长 RTL 执行预算 120 秒，另留 30 秒给 Gate 读取和服务响应。
_DEFAULT_TIMEOUT_S = 150.0


class SequenceExecutor(Node):
    '''Own the behavior service and its allowlisted AtomicAction clients.'''

    def __init__(self, action_timeout_s: float = _DEFAULT_TIMEOUT_S) -> None:
        super().__init__('sequence_executor')
        if action_timeout_s <= 0:
            raise ValueError('action_timeout_s must be positive')
        self._timeout_s = action_timeout_s
        config_path = (
            Path(get_package_share_directory('autonomous_flight_agent'))
            / 'config'
            / 'atomic_action_library.yaml'
        )
        config = yaml.safe_load(config_path.read_text(encoding='utf-8'))
        names = config.get('skills') if isinstance(config, dict) else None
        if not isinstance(names, list) or not names or any(
            not isinstance(name, str) or not name for name in names
        ) or len(names) != len(set(names)):
            raise ValueError('INVALID_ATOMIC_ACTION_LIBRARY')
        self._action_names = frozenset(names).intersection(ATOMIC_ACTION_REGISTRY)
        self._callbacks = ReentrantCallbackGroup()
        self._action_clients = {
            name: self.create_client(AtomicAction, name, callback_group=self._callbacks)
            for name in names if name in self._action_names
        }
        self.create_service(
            ExecuteBehavior,
            'execute_behavior',
            self.execute_behavior,
            callback_group=self._callbacks,
        )

    def _parse(self, behavior: str) -> list[tuple[str, str]]:
        '''委托组件进行完整序列校验。'''
        return parse_sequence(behavior, self._action_names)

    def execute_behavior(self, request: ExecuteBehavior.Request,
                         response: ExecuteBehavior.Response) -> ExecuteBehavior.Response:
        '''将服务请求交给执行流程并返回原有字段。'''
        result = execute_sequence(request.behavior, self._action_names, self.invoke)
        response.success, response.message, response.info = result.success, result.message, result.info
        return response

    def invoke(self, name: str, action_input: str, prev_output: str) -> ActionResult | None:
        '''保持原服务发现和调用预算，只转换 ROS 请求与响应。'''
        client = self._action_clients[name]
        if not client.wait_for_service(timeout_sec=self._timeout_s):
            raise ActionUnavailable(name)
        response_timeout = self._timeout_s
        if name == 'inspect_target':
            response_timeout = max(response_timeout, INSPECT_TARGET_RESPONSE_TIMEOUT_S)
        try:
            result = client.call(AtomicAction.Request(input=action_input, prev_output=prev_output),
                                 timeout_sec=response_timeout)
        except Exception as error:
            raise ActionCallFailed(str(error)) from error
        return None if result is None else ActionResult(result.success, result.output)
