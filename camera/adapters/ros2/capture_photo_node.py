'''拍照 Node：消息订阅、服务回调及部件装配。'''
from __future__ import annotations

import json
from functools import partial
from pathlib import Path
from tempfile import NamedTemporaryFile

import rclpy
from px4_msgs.msg import VehicleLocalPosition
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup, ReentrantCallbackGroup
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.qos import QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from rosllm_srvs.srv import AtomicAction, Observation
from sensor_msgs.msg import CameraInfo, Image

from camera.components.frame_buffer import FrameBuffer
from camera.components.photo_store import PhotoStore
from camera.contracts.capture_model import CaptureError
from camera.workflows.capture_photo import CapturePhoto


class CapturePhotoServer(Node):
    '''相机 ROS 订阅与原子动作服务，持有同一拍照流程。'''

    def __init__(self, output_dir: Path) -> None:
        '''先检查输出目录，再注册正式服务和消息订阅。'''
        self.output_dir = output_dir.resolve()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=self.output_dir):
            pass
        super().__init__('capture_photo_server', parameter_overrides=[
            Parameter('use_sim_time', value=True)])
        self.frames = FrameBuffer(rclpy.ok)
        self.capture_workflow = CapturePhoto(
            self.frames, PhotoStore(self.output_dir, self.frames, self.get_logger()), self.get_logger())
        callbacks = MutuallyExclusiveCallbackGroup()
        for message_type, topic, kind in (
            (Image, '/camera/image_raw', 'image'),
            (CameraInfo, '/camera/camera_info', 'info'),
            (VehicleLocalPosition, '/fmu/out/vehicle_local_position', 'position'),
        ):
            self.create_subscription(message_type, topic, partial(self.receive, kind),
                                     qos_profile_sensor_data, callback_group=callbacks)
        self.create_subscription(Clock, '/clock', self.receive_clock,
                                 QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT),
                                 callback_group=callbacks)
        self.create_service(Observation, 'get_camera_observation', self.get_camera_observation,
                            callback_group=ReentrantCallbackGroup())
        self.create_service(AtomicAction, 'capture_photo', self.capture,
                            callback_group=ReentrantCallbackGroup())


    def get_camera_observation(self, request: Observation.Request,
                               response: Observation.Response) -> Observation.Response:
        '''提供现有标定快照，读取失败时明确未知，不触发拍照。'''
        response.source = 'capture_photo_server/camera_info'
        try:
            response.observation = json.dumps(self.frames.camera_parameters(), allow_nan=False)
            response.success = True
            response.message = '当前配对相机参数；安装外参和光学坐标约定未核实'
        except CaptureError as error:
            response.success = False
            response.observation = ''
            response.message = str(error)
        return response

    def capture(self, request: AtomicAction.Request,
                response: AtomicAction.Response) -> AtomicAction.Response:
        '''转换请求并交付拍照流程的原始结果。'''
        output = self.capture_workflow.run(request.input)
        response.success = output['error_code'] is None
        response.output = json.dumps(output, ensure_ascii=False, allow_nan=False)
        return response

    def receive(self, kind: str, message: Image | CameraInfo | VehicleLocalPosition) -> None:
        '''将订阅消息交给缓存组件。'''
        self.frames.receive(kind, message)

    def receive_clock(self, message: Clock) -> None:
        '''将仿真时钟交给缓存组件。'''
        self.frames.receive_clock(message)
