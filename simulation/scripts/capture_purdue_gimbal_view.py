'''在 Purdue Gazebo 仿真中等待云台俯仰到位，再保存一张新的 ROS 图像。'''
from __future__ import annotations

import argparse
import json
import math
import os
import time
from pathlib import Path
from threading import Lock

import rclpy
from gz.msgs10.double_pb2 import Double
from gz.msgs10.model_pb2 import Model
from gz.transport13 import Node
from PIL import Image as PNG
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image

_STATE_TOPIC = '/afa/purdue/gimbal_pitch_state'
_COMMAND_TOPIC = '/model/x500_gimbal_0/command/gimbal_pitch'
_MODEL = 'x500_gimbal_0'
_JOINT = 'cgo3_camera_joint'
_YAW_JOINT = 'cgo3_vertical_arm_joint'
_TOLERANCE_DEG = 3
_HOLD_NS = 200_000_000


def main() -> None:
    '''从正式相机桥采集一帧并输出拍摄与到位的仿真时间。'''
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pitch-deg', type=float, required=True)
    parser.add_argument('--yaw-deg', type=float)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    if os.getenv('GZ_PARTITION') != 'afa_purdue_views' or not -85 <= args.pitch_deg <= 0:
        parser.error('需要 Purdue 仿真分区，俯仰角允许范围为 [-85, 0] 度')
    if args.yaw_deg is not None and not -60 <= args.yaw_deg <= 60:
        parser.error('偏航角允许范围为 [-60, 60] 度')
    output = args.output_dir
    output.mkdir(parents=True, exist_ok=True)
    if (output / 'camera.png').exists() or (output / 'result.json').exists():
        parser.error('输出目录已有拍摄结果')
    rclpy.init()
    ros_node = rclpy.create_node('purdue_gimbal_view')
    try:
        capture(ros_node, args.pitch_deg, output, yaw_deg=args.yaw_deg)
    except (RuntimeError, ValueError) as error:
        parser.exit(1, f'{error}\n')
    finally:
        ros_node.destroy_node()
        rclpy.try_shutdown()


def capture(ros_node, pitch_deg: float, output: Path, *, yaw_deg: float | None = None) -> None:
    '''向指定 Gazebo 云台发角度命令，等待所需的两轴反馈和新帧。'''
    transport = Node()
    publisher = transport.advertise(_COMMAND_TOPIC, Double)
    yaw_publisher = (
        transport.advertise(f'/model/{_MODEL}/command/gimbal_yaw', Double) if yaw_deg is not None else None
    )
    lock = Lock()
    latest_joint: tuple[int, float, int, float | None] | None = None
    first_in_range: int | None = None
    latest_frame: Image | None = None

    def on_joint(message: Model) -> None:
        '''记录指定关节的时间戳和实际角度，并累计到位时间。'''
        nonlocal latest_joint, first_in_range
        if message.name != _MODEL:
            return
        angles = {joint.name: math.degrees(joint.axis1.position) for joint in message.joint
                  if joint.HasField('axis1')}
        angle, yaw = angles.get(_JOINT), angles.get(_YAW_JOINT)
        if angle is None or (yaw_deg is not None and (yaw is None or not math.isfinite(yaw))):
            return
        stamp = message.header.stamp
        ns = stamp.sec * 1_000_000_000 + stamp.nsec
        if not math.isfinite(angle) or ns <= 0:
            return
        now = time.monotonic_ns()
        with lock:
            if latest_joint is not None and (ns <= latest_joint[0] or now - latest_joint[2] > 500_000_000):
                first_in_range = None
            latest_joint = ns, angle, now, yaw
            if abs(angle - pitch_deg) > _TOLERANCE_DEG or (
                yaw_deg is not None and yaw is not None and abs(yaw - yaw_deg) > _TOLERANCE_DEG
            ):
                first_in_range = None
            elif first_in_range is None:
                first_in_range = ns

    def on_image(message: Image) -> None:
        '''保存最近收到的 ROS 相机帧。'''
        nonlocal latest_frame
        latest_frame = message

    if not transport.subscribe(Model, _STATE_TOPIC, on_joint):
        raise RuntimeError('GIMBAL_STATE_SUBSCRIBE_FAILED')
    try:
        ros_node.create_subscription(Image, '/camera/image_raw', on_image, qos_profile_sensor_data)
        deadline = time.monotonic() + 15
        settled: tuple[int, float] | None = None
        while time.monotonic() < deadline:
            rclpy.spin_once(ros_node, timeout_sec=0.05)
            now = time.monotonic_ns()
            with lock:
                feedback = latest_joint
                start = first_in_range
            if feedback is None or now - feedback[2] > 500_000_000:
                settled = None
                continue
            publisher.publish(Double(data=math.radians(pitch_deg)))
            if yaw_publisher is not None and yaw_deg is not None:
                yaw_publisher.publish(Double(data=math.radians(yaw_deg)))
            if start is None or feedback[0] - start < _HOLD_NS:
                settled = None
                continue
            if settled is None:
                settled = feedback[:2]
            photo = latest_frame
            if photo is None or 'x500_gimbal_0' not in photo.header.frame_id:
                continue
            stamp = photo.header.stamp.sec * 1_000_000_000 + photo.header.stamp.nanosec
            if stamp <= settled[0]:
                continue
            if (photo.encoding != 'rgb8' or (photo.width, photo.height) != (1280, 720)
                    or photo.step != photo.width * 3 or len(photo.data) != photo.step * photo.height):
                raise ValueError('GIMBAL_IMAGE_INVALID')
            PNG.frombytes('RGB', (photo.width, photo.height), bytes(photo.data)).save(output / 'camera.png')
            result = {'requested_pitch_deg': pitch_deg, 'measured_pitch_deg': feedback[1],
                      'settled_stamp_ns': settled[0], 'image_stamp_ns': stamp,
                      'frame_id': photo.header.frame_id}
            if yaw_deg is not None:
                result.update(requested_yaw_deg=yaw_deg, measured_yaw_deg=feedback[3])
            (output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
            print(json.dumps(result))
            return
        raise RuntimeError('GIMBAL_OR_FRESH_FRAME_TIMEOUT')
    finally:
        transport.unsubscribe(_STATE_TOPIC)


if __name__ == '__main__':
    main()
