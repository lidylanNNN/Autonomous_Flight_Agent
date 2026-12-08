'''可执行入口：创建依赖和节点，管理运行与退出。'''
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import rclpy

from agent.adapters.ros2.agent_node import RosAgent, RosEnv
from agent.workflows.human_session import DEFAULT_MAX_DECISIONS, run_session
from tracing import TraceRecorder


def main(
    input_reader: Callable[[str], str] | None = None, *, trace_path: Path | None = None,
) -> None:
    '''创建目标主循环，每轮整组确认后执行；模型调用数由启动参数限制。'''

    owns_context = not rclpy.ok()
    if owns_context:
        rclpy.init()
    node = rclpy.create_node('ros_agent_srv')
    try:
        parameter = node.declare_parameter(
            'agent_trace_path', f'artifacts/agent_trace_{uuid4().hex}.jsonl',
        )
        resolved_path = trace_path if trace_path is not None else Path(str(parameter.value))
        recorder = TraceRecorder(resolved_path)
        node.get_logger().info(f'agent_trace_path={resolved_path}')
        env = RosEnv(node, recorder)
        agent = RosAgent(node, env.get_atomic_action_library(), recorder)
        run_session(env, agent, input_reader or input, is_running=rclpy.ok, logger=node.get_logger(),
                    record=recorder.record_agent_control,
                    max_decisions=node.declare_parameter('max_decisions', DEFAULT_MAX_DECISIONS).value)
    finally:
        node.destroy_node()
        if owns_context and rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
