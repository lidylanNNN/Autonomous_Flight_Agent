'''仅测试 RosAgent/RosEnv 与下层服务，不经过目标主循环，不证明用户确认。'''
import json
from collections.abc import Callable
from pathlib import Path

import rclpy

from agent.adapters.ros2.agent_node import RosAgent, RosEnv
from tracing import TraceRecorder


def test_temp_decision(behavior: str) -> str:
    '''将测试输入中的动作行编码为唯一的新模型格式，不处理生产回复。'''
    actions = [json.loads(line) for line in behavior.removeprefix('```json\n').removesuffix('\n```').splitlines()]
    return '```json\n'+json.dumps({'schema_version': 1, 'control': 'CONTINUE',
                                  'actions': actions, 'message': 'test_temp_action_regression'})+'\n```'


def test_temp_run_sequence(input_reader: Callable[[str], str], *, trace_path: Path) -> None:
    '''用人工脚本直接驱动实际环境步，保留原服务/Gate 故障回归；不调用正式 main。'''
    node = rclpy.create_node('test_temp_env_regression')
    try:
        recorder = TraceRecorder(trace_path)
        env = RosEnv(node, recorder)
        agent = RosAgent(node, env.get_atomic_action_library(), recorder)
        obs = env.get_obs()
        while rclpy.ok():
            try:
                human = input_reader('test_temp_sequence> ')
            except EOFError:
                return
            result = agent.get_action(human, obs)
            if not result.success:
                raise AssertionError(result.info)
            obs, _, _, _ = env.step(agent.extract_behavior(result))
    finally:
        node.destroy_node()
