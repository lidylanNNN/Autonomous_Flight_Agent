'''可执行入口：创建依赖和节点，管理运行与退出。'''
from __future__ import annotations

import argparse
from pathlib import Path

import rclpy
from rclpy.executors import MultiThreadedExecutor

from camera.adapters.ros2.capture_photo_node import CapturePhotoServer


def main() -> None:
    '''创建拍照节点；等待请求时持续接收相机、位置和时钟。'''
    parser = argparse.ArgumentParser(description='保存本次请求之后的新照片及来源信息')
    parser.add_argument('--output-dir', type=Path, default=Path('artifacts/photos'))
    arguments, ros_arguments = parser.parse_known_args()
    rclpy.init(args=ros_arguments)
    node = None
    executor = MultiThreadedExecutor(num_threads=3)
    try:
        node = CapturePhotoServer(arguments.output_dir)
        executor.add_node(node)
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        executor.shutdown()
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
