'''正式入口读取真实相机参数服务；ROS 消息、飞行观察及模型是明确替身。'''
import json
import time
from pathlib import Path
from threading import Thread
from unittest.mock import Mock, patch

import pytest
import rclpy
from rclpy.executors import MultiThreadedExecutor
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from rosllm_srvs.srv import LLM, Observation
from sensor_msgs.msg import CameraInfo, Image

from agent.entrypoints.ros_agent_srv import main
from camera.adapters.ros2.capture_photo_node import CapturePhotoServer
from camera.components.frame_buffer import FrameBuffer
from camera.contracts.capture_model import CaptureError


@pytest.mark.parametrize('test_input_fault', ['valid', 'old', 'reset', 'bad_info'])
def test_temp_camera_snapshot_boundaries(test_input_fault: str) -> None:
    '''直接构造帧缓存，旧参数、回退和坏标定均不可用；不依赖飞机位置。'''
    frames = FrameBuffer(lambda: True)
    image = Image(width=1280, height=960, encoding='rgb8', step=3840, data=bytes(3686400))
    image.header.stamp.sec = 2
    image.header.frame_id = 'test_temp_camera'
    info = CameraInfo(width=1280, height=960, header=image.header,
        k=[600.,0.,640.,0.,600.,480.,0.,0.,1.], p=[600.,0.,640.,0.,0.,600.,480.,0.,0.,0.,1.,0.])
    if test_input_fault == 'bad_info': info.k[0] = 0.
    clock = Clock(); clock.clock.sec = 2
    with patch('camera.components.frame_buffer.time.monotonic_ns', return_value=2_000_000_000):
        frames.receive_clock(clock)
        frames.receive('image',image)
        frames.receive('info',info)
    if test_input_fault == 'reset':
        clock.clock.sec = 1
        frames.receive_clock(clock)
    now = 2_600_000_001 if test_input_fault == 'old' else 2_000_000_000
    with patch('camera.components.frame_buffer.time.monotonic_ns', return_value=now):
        if test_input_fault != 'valid':
            with pytest.raises(CaptureError, match='CLOCK_RESET' if test_input_fault == 'reset' else 'FRAME_TIMEOUT'):
                frames.camera_parameters()
        else:
            output = frames.camera_parameters()
            assert output['camera_info']['k'] == list(info.k)
            assert output['mounting_transform'] is None and output['frame_convention'] == 'unverified'


def test_temp_camera_parameters_reach_formal_prompt(tmp_path: Path) -> None:
    '''实际 ROS 发布与服务把原始标定交给正式 main 的模型请求，零拍照零文件。'''
    rclpy.init()
    camera = CapturePhotoServer(tmp_path/'photos')
    camera.capture_workflow.run = Mock(side_effect=AssertionError('unexpected photo'))
    node = rclpy.create_node('test_temp_camera_sources')
    prompts = []
    image = Image(width=1280, height=960, encoding='rgb8', step=3840, data=bytes(3686400))
    image.header.frame_id = 'test_temp_camera'
    info = CameraInfo(width=1280, height=960, distortion_model='plumb_bob', d=[0.]*5,
        k=[600.,0.,640.,0.,600.,480.,0.,0.,1.], p=[600.,0.,640.,0.,0.,600.,480.,0.,0.,0.,1.,0.])
    publishers = [node.create_publisher(kind,topic,qos_profile_sensor_data) for kind,topic in [
        (Clock,'/clock'),(CameraInfo,'/camera/camera_info'),(Image,'/camera/image_raw')]]
    test_temp_tick_cnt = 0

    def test_temp_publish() -> None:
        '''发布合成且同步的相机消息，保留正式订阅处理，不提供飞机位置。'''
        nonlocal test_temp_tick_cnt
        test_temp_tick_cnt += 1
        clock = Clock(); clock.clock.sec = 2; clock.clock.nanosec = test_temp_tick_cnt*10_000_000
        image.header.stamp = clock.clock
        info.header = image.header
        for publisher,message in zip(publishers,(clock,info,image),strict=True): publisher.publish(message)

    def test_temp_obs(request: Observation.Request, response: Observation.Response) -> Observation.Response:
        '''仅替换飞行观察，明确没有真实飞机数据。'''
        response.success=True; response.source='test_temp_observation'; response.observation='test_temp_no_aircraft'
        return response

    def test_temp_model(request: LLM.Request, response: LLM.Response) -> LLM.Response:
        '''记录真正进入模型边界的参数，不运行 Provider 或任何动作。'''
        prompts.append(request.prompt)
        response.success=True; response.info='test_temp_model'
        response.response='```json\n{"schema_version":1,"control":"FINISH","actions":[],"message":"test_temp_finished"}\n```'
        return response

    node.create_timer(.05,test_temp_publish)
    node.create_service(Observation,'get_observation',test_temp_obs)
    node.create_service(LLM,'call_llm',test_temp_model)
    client=node.create_client(Observation,'get_camera_observation')
    executor=MultiThreadedExecutor(num_threads=4)
    executor.add_node(camera); executor.add_node(node)
    thread=Thread(target=executor.spin,daemon=True); thread.start()
    try:
        assert client.wait_for_service(timeout_sec=5)
        deadline=time.monotonic()+5
        while True:
            future=client.call_async(Observation.Request())
            while not future.done():
                assert time.monotonic()<deadline
                time.sleep(.01)
            if future.result().success: break
            assert time.monotonic()<deadline
            time.sleep(.05)
        test_temp_inputs=iter(['说明相机参数，不拍照。'])

        def test_temp_read_input(prompt: str) -> str:
            '''只输入一次目标，然后以 EOF 退出。'''
            try: return next(test_temp_inputs)
            except StopIteration: raise EOFError from None

        main(input_reader=test_temp_read_input,trace_path=tmp_path/'agent.jsonl')
        assert len(prompts)==1
        camera_data=json.loads(prompts[0].split('CameraParameters (camera module facts, not flight permission):\n')[1].splitlines()[0])
        assert camera_data['available'] and camera_data['source']=='capture_photo_server/camera_info'
        parameters=camera_data['parameters']
        assert parameters['camera_info']['width']==1280 and parameters['camera_info']['height']==960
        assert parameters['camera_info']['k']==list(info.k)
        assert parameters['mounting_transform'] is None and parameters['frame_convention']=='unverified'
        assert parameters['image_stamp_ns']>0
        assert not list(camera.output_dir.iterdir())
        camera.capture_workflow.run.assert_not_called()
    finally:
        executor.shutdown(); thread.join(timeout=5); camera.destroy_node(); node.destroy_node(); rclpy.shutdown()
