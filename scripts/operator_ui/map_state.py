'''从 PX4 实际报文保存地理位置和局部参考，供地图界面只读使用。'''
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import rclpy
from px4_msgs.msg import VehicleGlobalPosition, VehicleLocalPosition
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data


def main() -> None:
    '''在独立 ROS 节点中订阅位置，原子更新指定记录文件。'''
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    arguments, ros_arguments = parser.parse_known_args()
    rclpy.init(args=ros_arguments)
    node = MapState(arguments.output)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


class MapState(Node):
    '''持有本节点收到的原始位置字段，不从 Gazebo 真值合成 GPS。'''

    def __init__(self, output: Path) -> None:
        '''由命令入口创建节点及两个位置订阅。'''
        super().__init__('operator_map_state')
        self.output = output
        output.parent.mkdir(parents=True, exist_ok=True)
        self.state = {}
        self.create_subscription(VehicleLocalPosition, '/fmu/out/vehicle_local_position',
                                 self.local_position, qos_profile_sensor_data)
        self.create_subscription(VehicleGlobalPosition, '/fmu/out/vehicle_global_position',
                                 self.global_position, qos_profile_sensor_data)

    def local_position(self, message: VehicleLocalPosition) -> None:
        '''保留 PX4 局部参考和重置标记，及时暴露原点变化。'''
        self.state['local'] = {key: getattr(message, key) for key in (
            'x', 'y', 'z', 'xy_valid', 'z_valid', 'xy_global', 'z_global',
            'ref_lat', 'ref_lon', 'ref_alt', 'ref_timestamp',
            'xy_reset_counter', 'z_reset_counter')}
        self.state['local_received_at'] = time.time()
        self.save()

    def global_position(self, message: VehicleGlobalPosition) -> None:
        '''直接记录飞控全局位置及其接收时间。'''
        self.state['global'] = {key: getattr(message, key) for key in
                               ('lat', 'lon', 'alt', 'lat_lon_valid', 'alt_valid')}
        self.state['global_received_at'] = time.time()
        self.save()

    def save(self) -> None:
        '''使用同目录临时文件替换，避免 HTTP 读到半份 JSON。'''
        for name in ('local', 'global'):
            for key, value in self.state.get(name, {}).items():
                if isinstance(value, float) and not math.isfinite(value):
                    self.state[name][key] = None
        temporary = self.output.with_suffix('.tmp')
        temporary.write_text(json.dumps(self.state, allow_nan=False))
        temporary.replace(self.output)


if __name__ == '__main__':
    main()
