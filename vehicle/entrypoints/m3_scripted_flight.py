'''M3 独立调试入口：直接调用 PX4 Backend，不经过 Safety Gate。'''

from __future__ import annotations

import argparse
import asyncio
import json
from threading import Thread

import rclpy
from rclpy.executors import SingleThreadedExecutor

from vehicle.adapters.ros2.px4_command_plan_executor import Px4CommandPlanExecutor
from vehicle.adapters.ros2.px4_offboard_setpoint_adapter import (
    Px4OffboardSetpointAdapter,
)
from vehicle.adapters.ros2.px4_vehicle_command_adapter import (
    Px4VehicleCommandAdapter,
)
from vehicle.adapters.ros2.px4_world_state_adapter import Px4WorldStateAdapter
from vehicle.contracts.scripted_flight import ScriptedFlightParameters
from vehicle.contracts.skill_model import SkillExecutionStatus
from vehicle.workflows.flight_execution import (
    Px4Ros2FlightExecutionBackend,
)
from vehicle.workflows.scripted_flight import _run_when_vehicle_ready


def main() -> None:
    '''解析独立 M3 调试参数并执行固定飞行脚本。'''

    run_m3_debug(_parse_arguments())


def _parse_arguments() -> argparse.Namespace:
    '''只接受 M3 飞行调试参数，不接受任务指令或合同。'''

    parser = argparse.ArgumentParser(
        description='M3 debug only: run scripted PX4 flight directly, bypassing Safety Gate',
    )
    parser.add_argument('--takeoff-altitude-m', type=float, default=10.0)
    parser.add_argument('--goto-north-m', type=float, default=10.0)
    parser.add_argument('--goto-east-m', type=float, default=5.0)
    parser.add_argument('--goto-altitude-m', type=float, default=10.0)
    parser.add_argument('--acceptance-radius-m', type=float, default=1.0)
    parser.add_argument('--hold-duration-s', type=float, default=3.0)
    parser.add_argument('--skill-timeout-s', type=float, default=60.0)
    parser.add_argument('--startup-timeout-s', type=float, default=30.0)
    parser.add_argument(
        '--set-home-to-current',
        action='store_true',
        help='set PX4 Home to its current position when Home is unavailable',
    )
    return parser.parse_args()


def run_m3_debug(arguments: argparse.Namespace) -> None:
    '''创建并持有三个 ROS 适配器和 Backend，输出结果并在失败时退出。'''

    rclpy.init()
    world_state_adapter = Px4WorldStateAdapter()
    command_adapter = Px4VehicleCommandAdapter()
    offboard_adapter = Px4OffboardSetpointAdapter()
    executor = SingleThreadedExecutor()
    nodes = (world_state_adapter, command_adapter, offboard_adapter)
    for node in nodes:
        executor.add_node(node)
    ros_thread = Thread(target=executor.spin, name='flight-agent-ros', daemon=True)
    ros_thread.start()

    backend = Px4Ros2FlightExecutionBackend(
        state_reader=world_state_adapter.read_world_state,
        plan_executor=Px4CommandPlanExecutor(command_adapter),
        offboard_adapter=offboard_adapter,
    )
    exit_code = 0
    try:
        parameters = ScriptedFlightParameters(
            takeoff_altitude_m=arguments.takeoff_altitude_m,
            goto_north_m=arguments.goto_north_m,
            goto_east_m=arguments.goto_east_m,
            goto_altitude_m=arguments.goto_altitude_m,
            acceptance_radius_m=arguments.acceptance_radius_m,
            hold_duration_s=arguments.hold_duration_s,
            skill_timeout_s=arguments.skill_timeout_s,
        )
        results = asyncio.run(
            _run_when_vehicle_ready(
                backend,
                world_state_adapter,
                command_adapter,
                parameters,
                startup_timeout_s=arguments.startup_timeout_s,
                set_home_to_current=arguments.set_home_to_current,
            )
        )
        if not results or results[-1].status is not SkillExecutionStatus.SUCCEEDED:
            exit_code = 1
    except (KeyboardInterrupt, OSError, RuntimeError, TimeoutError, ValueError) as error:
        print(json.dumps({'type': 'script_error', 'error': str(error)}, sort_keys=True))
        exit_code = 1
    finally:
        executor.shutdown()
        ros_thread.join(timeout=5.0)
        for node in reversed(nodes):
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
    if exit_code:
        raise SystemExit(exit_code)














if __name__ == '__main__':
    main()
