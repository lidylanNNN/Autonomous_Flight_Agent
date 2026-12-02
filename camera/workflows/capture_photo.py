'''单次拍照流程，不创建节点。'''
from __future__ import annotations

import json
import time
from threading import Lock
from typing import Any

from camera.components.frame_buffer import FrameBuffer
from camera.components.photo_store import PhotoStore
from camera.contracts.capture_model import CaptureError

_ERROR_MESSAGES = {
    'INVALID_INPUT': '拍照参数必须是空 JSON 对象',
    'BUSY': '上一张照片仍在处理，请稍后再试',
    'CLOCK_UNAVAILABLE': '尚未收到有效且持续前进的仿真时钟',
    'CLOCK_RESET': '仿真时钟发生回退，请重启拍照服务',
    'FRAME_TIMEOUT': '5 秒内没有收到符合要求的新图片和相机参数',
    'POSITION_UNAVAILABLE': '飞机位置缺失、过期或无效',
    'SAVE_FAILED': '照片或来源信息未能完整保存和核对',
}

class CapturePhoto:
    '''处理单次拍照，保留并发锁、超时、时钟与保存失败语义。'''

    def __init__(self, frames: FrameBuffer, store: PhotoStore, logger: Any) -> None:
        '''由 Node 创建并持有，所有请求共享同一把忙碌锁。'''
        self.frames, self.store, self.logger = frames, store, logger
        self._busy = Lock()

    def run(self, input_text: str) -> dict[str, Any]:
        '''检查参数，等待新图，保存后返回原契约内容。'''
        started = time.monotonic_ns()
        output = {'source': 'capture_photo_server', 'photo_id': None, 'image_path': None,
                  'metadata_path': None, 'sha256': None, 'error_code': None, 'message': ''}
        acquired = False
        try:
            try:
                if json.loads(input_text) != {}:
                    raise ValueError('拍照参数必须为空对象')
            except (ValueError, TypeError) as error:
                raise CaptureError('INVALID_INPUT') from error
            acquired = self._busy.acquire(blocking=False)
            if not acquired:
                raise CaptureError('BUSY')
            with self.frames._condition:
                if self.frames._clock_reset_detected:
                    raise CaptureError('CLOCK_RESET')
                if not self.frames.clock_ready(time.monotonic_ns()):
                    raise CaptureError('CLOCK_UNAVAILABLE')
                baseline = max(self.frames._clock, self.frames._highest)
                image, info, timing, position = self.frames.wait_frame(started, baseline)
            try:
                output.update(self.store.save(image, info, timing, position))
            except CaptureError:
                raise
            except Exception as error:
                self.logger.error(f'保存照片失败: {error}')
                raise CaptureError('SAVE_FAILED') from error
            output['message'] = '照片和来源信息已保存'
        except CaptureError as error:
            output['error_code'] = str(error)
            output['message'] = _ERROR_MESSAGES.get(str(error), '拍照未完成')
        except Exception as error:  # noqa: BLE001 -- ROS 回调边界必须返回契约失败响应
            output['error_code'], output['message'] = 'SERVICE_ERROR', str(error)
            self.logger.error(f'拍照内部异常: {error}')
        finally:
            if acquired:
                self._busy.release()
        return output
