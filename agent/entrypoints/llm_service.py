'''可执行入口：创建依赖和节点，管理运行与退出。'''
from __future__ import annotations

import rclpy

from agent.adapters.ros2.llm_node import LLMNode


def main() -> None:
    '''启动从环境读取连接配置的模型服务。'''

    rclpy.init()
    node = LLMNode()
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
