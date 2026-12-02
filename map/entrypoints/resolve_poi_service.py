'''可执行入口：创建依赖和节点，管理运行与退出。'''
from __future__ import annotations

import argparse
from pathlib import Path

import rclpy
from ament_index_python.packages import get_package_share_directory

from map.adapters.ros2.resolve_poi_node import ResolvePoiServer


def main() -> None:
    '''先校验目录再发布服务；缺失或错误目录非零退出。'''
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog', type=Path, default=None)
    arguments = parser.parse_args()
    path = arguments.catalog or Path(get_package_share_directory('autonomous_flight_agent')) / 'config/places.json'
    rclpy.init()
    node = None
    try:
        node = ResolvePoiServer(path)
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, TypeError) as error:
        parser.exit(2, f'地图目录不可用：{error}\n')
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
