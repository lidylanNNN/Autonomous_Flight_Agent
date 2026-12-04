'''只读采集相机和指定 Gazebo 窗口，供任务台显示最新画面。'''
from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from pathlib import Path
from threading import Event, Thread


def main() -> None:
    '''创建有界显示采集进程，不调用 Agent 或拍照工具。'''
    import rclpy
    from rclpy.node import Node
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import Image

    parser = argparse.ArgumentParser()
    parser.add_argument('--output-dir', required=True, type=Path)
    parser.add_argument('--gazebo-window-id', type=lambda value: int(value, 0))
    args = parser.parse_args()
    if args.gazebo_window_id is not None:
        title = subprocess.check_output(['xprop', '-id', str(args.gazebo_window_id),
                                         'WM_NAME', '_NET_WM_NAME'], text=True, timeout=3)
        if args.gazebo_window_id <= 0 or '"Gazebo Sim"' not in title:
            raise ValueError('只允许采集 Gazebo Sim 窗口')
    args.output_dir.mkdir(parents=True, exist_ok=True)
    rclpy.init()
    node = Node('operator_ui_frames')
    latest: list[object] = [None, 0.0]
    previous_stamp: tuple[int, int] | None = None
    stopped = Event()

    def receive(message: Image) -> None:
        '''仅保留最新一帧，相同时间戳不刷新接收时效。'''
        nonlocal previous_stamp
        stamp = (message.header.stamp.sec, message.header.stamp.nanosec)
        if stamp != previous_stamp and 0 < message.width * message.height <= 4_000_000:
            previous_stamp = stamp
            latest[:] = [message, time.monotonic()]

    def publish_camera() -> None:
        '''以五帧每秒的上限编码一次新帧，拒绝过期及坏数据。'''
        message, received = latest
        if message is None or time.monotonic() - received > 2:
            return
        latest[0] = None
        try:
            write_frame(args.output_dir, 'camera', encode_camera(message))
        except (ValueError, TypeError) as error:
            node.get_logger().warning(f'相机显示帧无效：{error}')

    node.create_subscription(Image, '/camera/image_raw', receive, qos_profile_sensor_data)
    node.create_timer(0.2, publish_camera)
    process = None
    thread = None
    if args.gazebo_window_id is not None:
        if args.gazebo_window_id <= 0:
            raise ValueError('必须指定实际 Gazebo 窗口，禁止采集根窗口')
        process = subprocess.Popen([
            'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-threads', '1',
            '-f', 'x11grab', '-framerate', '5', '-window_id', str(args.gazebo_window_id),
            '-i', os.environ.get('DISPLAY', ':0'), '-vf',
            "scale=w='min(960,iw)':h='min(960,ih)':force_original_aspect_ratio=decrease",
            '-threads', '1', '-c:v', 'mjpeg', '-q:v', '7', '-f', 'image2pipe', 'pipe:1',
        ], stdout=subprocess.PIPE)
        thread = Thread(target=read_window, args=(process, args.output_dir, stopped), daemon=True)
        thread.start()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        stopped.set()
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        if thread is not None:
            thread.join(timeout=3)
        node.destroy_node()
        rclpy.try_shutdown()


def encode_camera(message: object) -> bytes:
    '''尊重 ROS 行步长和编码，缩小到最长边 960 像素后编码 JPEG。'''
    import cv2
    import numpy as np

    channels = {'rgb8': 3, 'bgr8': 3, 'mono8': 1}.get(message.encoding)
    if channels is None or not 0 < message.width * message.height <= 4_000_000:
        raise ValueError('不支持的图像编码或尺寸')
    if not message.width * channels <= message.step <= message.width * channels + 65536:
        raise ValueError('图像行步长无效')
    if len(message.data) != message.height * message.step or len(message.data) > 16_000_000:
        raise ValueError('图像数据长度无效')
    image = np.frombuffer(message.data, dtype=np.uint8).reshape(message.height, message.step)
    image = image[:, :message.width * channels].reshape(message.height, message.width, channels)
    if message.encoding == 'rgb8':
        image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
    ratio = min(1.0, 960 / max(message.width, message.height))
    if ratio < 1:
        image = cv2.resize(image, (max(1, int(message.width * ratio)),
                                   max(1, int(message.height * ratio))))
    success, encoded = cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, 65])
    if not success:
        raise ValueError('JPEG 编码失败')
    return encoded.tobytes()


def read_window(process: subprocess.Popen, output: Path, stopped: Event) -> None:
    '''消费有界 JPEG 管道，断流后不伪造新画面或更新时间。'''
    buffer = bytearray()
    while not stopped.is_set():
        chunk = process.stdout.read1(65536)
        if not chunk:
            return
        buffer.extend(chunk)
        if len(buffer) > 2_000_000:
            buffer.clear()
            continue
        while (end := buffer.find(b'\xff\xd9')) >= 0:
            start = buffer.find(b'\xff\xd8')
            if 0 <= start < end:
                write_frame(output, 'gazebo', bytes(buffer[start:end + 2]))
            del buffer[:end + 2]


def write_frame(output: Path, source: str, jpeg: bytes) -> None:
    '''原子替换固定的最新帧和元数据，不积累图片文件。'''
    if source not in {'camera', 'gazebo'}:
        raise ValueError('显示来源无效')
    if not 0 < len(jpeg) <= 1_000_000:
        raise ValueError('显示帧大小超过限制')
    for suffix, payload in [('jpg', jpeg), ('json', json.dumps({'updated_at': time.time(),
                             'source': source}).encode())]:
        target = output / f'{source}.{suffix}'
        temporary = target.with_suffix('.' + suffix + '.tmp')
        temporary.write_bytes(payload)
        temporary.replace(target)


if __name__ == '__main__':
    main()
