'''图像缓存、时效与时钟回退处理。'''
from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from math import isfinite
from threading import Condition
from typing import Any, cast
from uuid import uuid4

from px4_msgs.msg import VehicleLocalPosition
from rosgraph_msgs.msg import Clock
from rosidl_runtime_py.convert import message_to_ordereddict
from sensor_msgs.msg import CameraInfo, Image

from camera.contracts.capture_model import CaptureError


class FrameBuffer:
    '''持有有限帧缓存、位置和时钟；使用原有条件锁同步。'''

    def __init__(self, is_running: Callable[[], bool]) -> None:
        '''由拍照 Node 创建；服务等待时订阅继续更新缓存。'''
        self.is_running = is_running
        self._condition = Condition()
        self._images: deque[tuple[Image, int]] = deque(maxlen=20)
        self._infos: dict[int, CameraInfo] = {}
        self._position: tuple[VehicleLocalPosition, int] | None = None
        self._clock = self._progress = self._highest = 0
        self._clock_reset_detected = False
        self._process_id = str(uuid4())

    def camera_parameters(self) -> dict[str, Any]:
        '''只读当前有效配对帧的标定，不等待新照片或读取飞机位置。'''
        with self._condition:
            if self._clock_reset_detected:
                raise CaptureError('CLOCK_RESET')
            now = time.monotonic_ns()
            if not self.clock_ready(now):
                raise CaptureError('CLOCK_UNAVAILABLE')
            for image, received in reversed(self._images):
                info = self._infos.get(stamp_ns(image))
                if (0 <= now - received <= 500_000_000
                        and 0 <= self._clock - stamp_ns(image) <= 500_000_000
                        and valid_frame(image, info)):
                    return {'camera_info': {'source_topic': '/camera/camera_info',
                                             **message_to_ordereddict(info)},
                            'image_stamp_ns': stamp_ns(image), 'mounting_transform': None,
                            'frame_convention': 'unverified'}
            raise CaptureError('FRAME_TIMEOUT')

    def wait_frame(self, started: int, baseline: int) -> tuple[
            Image, CameraInfo, dict[str, int | str], VehicleLocalPosition]:
        '''在条件锁内等候新帧；等待时释放锁，让订阅回调继续更新数据。'''
        while self.is_running():
            now = time.monotonic_ns()
            if self._clock_reset_detected:
                raise CaptureError('CLOCK_RESET')
            if now - started >= 5_000_000_000:
                break
            for image, received in self._images:
                info = self._infos.get(stamp_ns(image))
                if (received <= started or stamp_ns(image) <= baseline or
                        not self.clock_ready(now) or not 0 <= now - received <= 500_000_000 or
                        not 0 <= self._clock - stamp_ns(image) <= 500_000_000 or
                        not valid_frame(image, info)):
                    continue
                if self._position is None:
                    raise CaptureError('POSITION_UNAVAILABLE')
                position, position_received = self._position
                if (not 0 <= now - position_received <= 500_000_000 or
                        not position.xy_valid or not position.z_valid or
                        not all(isfinite(value) for value in (position.x, position.y, position.z))):
                    raise CaptureError('POSITION_UNAVAILABLE')
                timing: dict[str, int | str] = {'clock_ns': self._clock, 'request_monotonic_ns': started,
                          'image_received_monotonic_ns': received, 'selected_monotonic_ns': now,
                          'position_received_monotonic_ns': position_received,
                          'process_id': self._process_id}
                return image, cast(CameraInfo, info), timing, position
            self._condition.wait(timeout=min(0.05, (5_000_000_000 - now + started) / 1e9))
        raise CaptureError('FRAME_TIMEOUT')


    def clock_ready(self, now: int) -> bool:
        '''仿真时钟必须非零，且在最近一秒内前进过。'''
        return self._clock > 0 and 0 <= now - self._progress <= 1_000_000_000


    def receive(self, kind: str, message: Image | CameraInfo | VehicleLocalPosition) -> None:
        '''记录消息及本地接收时间，不允许回退后继续填充缓存。'''
        with self._condition:
            if self._clock_reset_detected:
                return
            if kind == 'image':
                self._images.append((message, time.monotonic_ns()))
                self._highest = max(self._highest, stamp_ns(message))
            elif kind == 'info':
                self._infos[stamp_ns(message)] = message
                if len(self._infos) > 120:
                    del self._infos[next(iter(self._infos))]
            else:
                self._position = message, time.monotonic_ns()
            self._condition.notify_all()


    def receive_clock(self, message: Clock) -> None:
        '''已观察到时钟回退后清空缓存并锁定，直到重启服务。'''
        with self._condition:
            clock = message.clock.sec * 10**9 + message.clock.nanosec
            if clock < self._clock:
                self._clock_reset_detected = True
                self._images.clear()
                self._infos.clear()
                self._position = None
            if clock > self._clock:
                self._progress = time.monotonic_ns()
            self._clock = clock
            self._condition.notify_all()


def stamp_ns(message: Image | CameraInfo) -> int:
    '''读取相机消息的源仿真时间，单位纳秒。'''
    return cast(int, message.header.stamp.sec * 10**9 + message.header.stamp.nanosec)

def valid_frame(image: Image, info: CameraInfo | None) -> bool:
    '''检查冻结相机的图像布局、参数对应及标定数字。'''
    return bool(info is not None and stamp_ns(image) > 0 and
                stamp_ns(image) == stamp_ns(info) and image.header.frame_id and
                image.header.frame_id == info.header.frame_id and
                image.width == info.width == 1280 and image.height == info.height and
                (image.height == 960 or (
                    image.height == 720 and image.header.frame_id == 'x500_gimbal_0/camera_link/camera'
                )) and
                image.encoding == 'rgb8' and image.step == 3840 and len(image.data) == image.height * image.step and
                all(isfinite(value) for value in (*info.k, *info.p, *info.r, *info.d)) and
                info.k[0] > 0 and info.k[4] > 0 and info.k[8] == 1 and
                info.p[0] > 0 and info.p[5] > 0)

def position_metadata(position: VehicleLocalPosition) -> dict[str, Any]:
    '''保存原始 PX4 位置及来源；不可用的全局参考使用 null。'''
    fields = ['timestamp', 'timestamp_sample', 'x', 'y', 'z', 'xy_valid', 'z_valid', 'ref_timestamp',
              'ref_lat', 'ref_lon', 'ref_alt', 'xy_global', 'z_global', 'xy_reset_counter',
              'z_reset_counter']
    result = dict(source_topic='/fmu/out/vehicle_local_position',
                  source_type='px4_msgs/msg/VehicleLocalPosition',
                  **{key: getattr(position, key) for key in fields})
    for key, valid in (('ref_lat', position.xy_global), ('ref_lon', position.xy_global),
                       ('ref_alt', position.z_global)):
        if not valid or not isfinite(result[key]):
            result[key] = None
    return result
