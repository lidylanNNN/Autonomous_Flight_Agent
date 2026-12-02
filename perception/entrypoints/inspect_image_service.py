'''可执行入口：创建依赖和节点，管理运行与退出。'''
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import rclpy
from rclpy.executors import MultiThreadedExecutor

from perception.adapters.ros2.inspect_image_node import InspectImageServer
from perception.contracts.inspection_model import InspectError
from perception.workflows.inspect_photo import inspect_photo


def main() -> None:
    '''生产入口创建节点；内部子进程模式执行一次文件核对与检测。'''
    parser = argparse.ArgumentParser(description='检查上一项拍照图片中的人物')
    parser.add_argument('--photo-root', type=Path, default=Path('artifacts/photos'))
    parser.add_argument('--worker', action='store_true', help=argparse.SUPPRESS)
    arguments, ros_arguments = parser.parse_known_args()
    if arguments.worker:
        try:
            result = inspect_photo(arguments.photo_root, json.load(sys.stdin))
        except InspectError as error:
            result = {'error_code': str(error)}
        print(json.dumps(result, allow_nan=False), flush=True)
        return
    rclpy.init(args=ros_arguments)
    node = None
    executor = MultiThreadedExecutor(num_threads=2)
    try:
        node = InspectImageServer(arguments.photo_root)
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
