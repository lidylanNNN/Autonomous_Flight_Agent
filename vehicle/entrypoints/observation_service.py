'''可执行入口：创建依赖和节点，管理运行与退出。'''
from __future__ import annotations

import rclpy
from rclpy.executors import MultiThreadedExecutor

from vehicle.adapters.ros2.observation_manager_node import ObservationManagerNode
from vehicle.adapters.ros2.px4_world_state_adapter import Px4WorldStateAdapter


def main() -> None:
    '''Run observation service and PX4 subscriptions in one executor.'''

    rclpy.init()
    state_source = Px4WorldStateAdapter()
    node = ObservationManagerNode(state_source)
    executor = MultiThreadedExecutor(num_threads=2)
    executor.add_node(node)
    executor.add_node(node.state_source)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        executor.shutdown()
        node.state_source.destroy_node()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
