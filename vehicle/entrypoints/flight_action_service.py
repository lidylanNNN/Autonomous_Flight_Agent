'''可执行入口：创建依赖和节点，管理运行与退出。'''
from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path

import rclpy
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node

from safety.components.config import load_safety_constraints
from safety.components.supervisor import SafetySupervisor
from safety.contracts.constraints import MissionConstraints
from safety.contracts.safety_model import ControlAuthority
from safety.workflows.execution_gate import SafetyExecutionGate
from tracing import TraceRecorder
from vehicle.adapters.ros2.flight_atomic_action_node import FlightAtomicActionServer
from vehicle.adapters.ros2.px4_command_plan_executor import Px4CommandPlanExecutor
from vehicle.adapters.ros2.px4_offboard_setpoint_adapter import (
    Px4OffboardSetpointAdapter,
)
from vehicle.adapters.ros2.px4_parameter_adapter import Px4ParameterAdapter
from vehicle.adapters.ros2.px4_vehicle_command_adapter import Px4VehicleCommandAdapter
from vehicle.adapters.ros2.px4_world_state_adapter import Px4WorldStateAdapter
from vehicle.contracts.controller_speed_limit_protocol import ControllerSpeedLimitProtocol
from vehicle.contracts.flight_execution_protocol import FlightExecutionBackendProtocol
from vehicle.workflows.flight_execution import (
    Px4Ros2FlightExecutionBackend,
)


def build_flight_atomic_action_server(
    constraints: MissionConstraints,
    backend: FlightExecutionBackendProtocol,
    *,
    trace_path: Path,
    authority_reader: Callable[[], ControlAuthority],
    speed_limit_source: ControllerSpeedLimitProtocol,
) -> FlightAtomicActionServer:
    '''Build the same service and gate used by the production entrypoint.'''

    gate = SafetyExecutionGate(
        SafetySupervisor(speed_limit_source, policy_version='mx4-flight-actions-evidence-first-v1'),
        backend,
        TraceRecorder(trace_path),
        authority_reader,
    )
    return FlightAtomicActionServer(constraints, backend, gate)


def main() -> None:
    '''启动飞行动作服务；V1 受控 SITL 假定操作员已授权。'''

    parser = argparse.ArgumentParser(description=(
        'Run flight services for V1 controlled SITL; '
        'assumes the operator has authorized the Agent'
    ))
    parser.add_argument('--safety-json', required=True, type=Path)
    parser.add_argument('--trace-path', type=Path, default=Path('artifacts/flight_trace.jsonl'))
    arguments = parser.parse_args()
    constraints = load_safety_constraints(arguments.safety_json)

    rclpy.init()
    nodes: list[Node] = []
    executor = MultiThreadedExecutor(num_threads=4)
    try:
        world_state = Px4WorldStateAdapter()
        nodes.append(world_state)
        command_adapter = Px4VehicleCommandAdapter()
        nodes.append(command_adapter)
        offboard_adapter = Px4OffboardSetpointAdapter()
        nodes.append(offboard_adapter)
        backend = Px4Ros2FlightExecutionBackend(
            state_reader=world_state.read_world_state,
            plan_executor=Px4CommandPlanExecutor(command_adapter),
            offboard_adapter=offboard_adapter,
        )
        server = build_flight_atomic_action_server(
            constraints,
            backend,
            trace_path=arguments.trace_path,
            authority_reader=lambda: ControlAuthority.AGENT_ALLOWED,
            speed_limit_source=Px4ParameterAdapter(),
        )
        nodes.append(server)
        server.get_logger().info(
            'V1 controlled SITL: assumes the operator has authorized the Agent '
            '(AGENT_ALLOWED); all other Safety checks remain active.'
        )
        for node in nodes:
            executor.add_node(node)
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        executor.shutdown()
        for node in reversed(nodes):
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
