'''检测 Node：参数校验、服务响应与并发保护。'''
from __future__ import annotations

import json
import time
from pathlib import Path
from threading import Lock
from typing import Any

from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.node import Node
from rosllm_srvs.srv import AtomicAction

from perception.components.detector import create_detector
from perception.components.inspection_worker import InspectionWorker
from perception.components.photo_reference import parse_reference
from perception.contracts.inspection_model import _MEDIA_FIELDS, InspectError


class InspectImageServer(Node):
    '''持有照片根目录和并发锁，每次只运行一个检测子进程。'''

    def __init__(self, photo_root: Path) -> None:
        '''先检查目录和工具，依赖无效时不发布服务。'''
        self.photo_root = photo_root.resolve(strict=True)
        if not self.photo_root.is_dir():
            raise ValueError('照片根目录必须是目录')
        next(self.photo_root.iterdir(), None)
        detector, self.tool = create_detector()
        del detector
        self._busy = Lock()
        super().__init__('inspect_image_server')
        self.worker = InspectionWorker(self.photo_root, self.get_logger())
        self.create_service(AtomicAction, 'inspect_image', self.inspect,
                            callback_group=ReentrantCallbackGroup())

    def inspect(self, request: AtomicAction.Request,
                response: AtomicAction.Response) -> AtomicAction.Response:
        '''验证请求并运行子进程；未检出成功返回，故障返回空引用。'''
        started = time.monotonic()
        output: dict[str, Any] = dict.fromkeys((*_MEDIA_FIELDS, 'target_class', 'tool',
                                               'detections', 'detection_cnt', 'error_code'))
        output.update(source='inspect_image_server', message='')
        acquired = False
        try:
            try:
                if json.loads(request.input) != {'target_class': 'person'}:
                    raise ValueError('只支持 target_class=person')
            except (ValueError, TypeError) as error:
                raise InspectError('INVALID_INPUT') from error
            output['target_class'] = 'person'
            reference = parse_reference(request.prev_output)
            acquired = self._busy.acquire(blocking=False)
            if not acquired or (self.worker._worker is not None and self.worker._worker.poll() is None):
                raise InspectError('BUSY')
            result = self.run_worker(reference)
            if result.get('error_code'):
                raise InspectError(result['error_code'])
            output.update(result)
            output['message'] = '检测完成' if result['detection_cnt'] else '该图片未检出人物'
        except InspectError as error:
            output['error_code'], output['message'] = str(error), f'检测失败：{error}'
        except Exception as error:  # noqa: BLE001 -- ROS 服务边界统一返回失败
            output['error_code'], output['message'] = 'SERVICE_ERROR', str(error)
        finally:
            if acquired:
                self._busy.release()
        response.success = output['error_code'] is None
        response.output = json.dumps(output, ensure_ascii=False, allow_nan=False)
        self.get_logger().info(f'photo_id={output["photo_id"]} tool={self.tool} '
                               f'elapsed_s={time.monotonic()-started:.3f} '
                               f'error_code={output["error_code"]}')
        return response

    def run_worker(self, reference: dict[str, Any]) -> dict[str, Any]:
        '''由工作进程组件限时完成一次检测。'''
        return self.worker.run_worker(reference)
