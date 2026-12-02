'''照片写入、内容核对及原子交付。'''
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any
from uuid import uuid4

from PIL import Image as PngImage
from px4_msgs.msg import VehicleLocalPosition
from rosidl_runtime_py.convert import message_to_ordereddict
from sensor_msgs.msg import CameraInfo, Image

from camera.components.frame_buffer import FrameBuffer, position_metadata, stamp_ns
from camera.contracts.capture_model import CaptureError


class PhotoStore:
    '''保存照片与来源，发布目录前在原条件锁内再次检查时钟。'''

    def __init__(self, output_dir: Path, frames: FrameBuffer, logger: Any) -> None:
        '''由拍照入口链路创建，保存使用同一帧缓存的回退标志。'''
        self.output_dir, self.frames, self.logger = output_dir, frames, logger

    def save(self, image: Image, info: CameraInfo, timing: dict[str, int | str],
             position: VehicleLocalPosition) -> dict[str, str]:
        '''写入临时目录并重新核对；确认未回退后才交付完整目录。'''
        photo_id = str(uuid4())
        final = self.output_dir / photo_id
        temporary = self.output_dir / f'.tmp-{photo_id}'
        temporary.mkdir()
        try:
            pixels = bytes(image.data)
            PngImage.frombytes('RGB', (image.width, image.height), pixels).save(temporary/'image.png')
            sha256 = hashlib.sha256((temporary/'image.png').read_bytes()).hexdigest()
            result = {'photo_id': photo_id, 'image_path': str(final/'image.png'),
                      'metadata_path': str(final/'metadata.json'), 'sha256': sha256}
            metadata: dict[str, Any] = {'schema_version': 1, 'photo_id': photo_id, 'image_path': result['image_path'],
                        'sha256': sha256, 'timing': timing, 'vehicle_position': position_metadata(position),
                        'image': {'source_topic': '/camera/image_raw', 'stamp_ns': stamp_ns(image)},
                        'camera_info': {'source_topic': '/camera/camera_info',
                                        **message_to_ordereddict(info)}}
            metadata['image'].update(frame_id=image.header.frame_id, **{
                key: getattr(image, key) for key in ('width', 'height', 'encoding', 'step')})
            metadata_path = temporary/'metadata.json'
            metadata_path.write_text(json.dumps(metadata, allow_nan=False), encoding='utf-8')
            with PngImage.open(temporary/'image.png') as saved:
                if saved.mode != 'RGB' or saved.size != (image.width, image.height) or saved.tobytes() != pixels:
                    raise ValueError('PNG 内容不对应')
            if (json.loads(metadata_path.read_text()) != metadata or
                    hashlib.sha256((temporary/'image.png').read_bytes()).hexdigest() != sha256):
                raise ValueError('来源信息不对应')
            with self.frames._condition:
                if self.frames._clock_reset_detected:
                    raise CaptureError('CLOCK_RESET')
                if final.exists():
                    raise FileExistsError(final)
                temporary.rename(final)
            return result
        finally:
            if temporary.exists():
                try:
                    shutil.rmtree(temporary)
                except OSError as error:
                    self.logger.error(f'无法清理临时照片 {temporary}: {error}')
