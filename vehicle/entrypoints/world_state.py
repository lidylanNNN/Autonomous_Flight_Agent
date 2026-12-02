'''可执行入口：创建依赖和节点，管理运行与退出。'''
from __future__ import annotations

import rclpy

from vehicle.adapters.ros2.px4_world_state_adapter import Px4WorldStateAdapter


def main() -> None:
    '''启动 WorldState ROS 2 节点。'''

    rclpy.init()
    node = Px4WorldStateAdapter()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
