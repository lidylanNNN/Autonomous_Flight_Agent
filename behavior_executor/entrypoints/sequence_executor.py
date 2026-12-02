'''行为服务 executable：创建节点与多线程执行器。'''
import rclpy
from rclpy.executors import MultiThreadedExecutor

from behavior_executor.adapters.ros2.sequence_executor_node import SequenceExecutor


def main() -> None:
    '''Run the ROS 2 behavior service with concurrent action response handling.'''

    rclpy.init()
    node = SequenceExecutor()
    executor = MultiThreadedExecutor(num_threads=2)
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        executor.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

if __name__ == '__main__':
    main()
