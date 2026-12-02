'''核对照片与元数据后执行检测，不创建 ROS 对象。'''
from __future__ import annotations

import hashlib
import json
import math
from io import BytesIO
from pathlib import Path
from typing import Any

from perception.components.detector import _PARAMETERS, create_detector
from perception.contracts.inspection_model import _MEDIA_FIELDS, InspectError


def inspect_photo(photo_root: Path, reference: dict[str, Any]) -> dict[str, Any]:
    '''核对同一份 PNG 字节后调用真实 HOG，保留原始框和分数。'''
    import numpy as np
    from PIL import Image
    try:
        root = photo_root.resolve(strict=True)
        directory = root / reference['photo_id']
        for key, filename in (('image_path', 'image.png'), ('metadata_path', 'metadata.json')):
            path = Path(reference[key]).resolve(strict=True)
            if not path.is_relative_to(root) or path != directory / filename:
                raise ValueError('图片引用不在指定照片目录')
        metadata = json.loads(Path(reference['metadata_path']).read_text())
        if (type(metadata['schema_version']) is not int or metadata['schema_version'] != 1 or
                any(metadata[key] != reference[key] for key in ('photo_id', 'image_path', 'sha256'))):
            raise ValueError('元数据与引用不对应')
        pixels = Path(reference['image_path']).read_bytes()
        if hashlib.sha256(pixels).hexdigest() != reference['sha256']:
            raise ValueError('图片哈希不符')
        with Image.open(BytesIO(pixels)) as image:
            if (image.format != 'PNG' or image.mode != 'RGB' or image.size != (1280, 960) or
                    (metadata['image']['width'], metadata['image']['height']) != image.size):
                raise ValueError('图片格式或尺寸不符')
            bgr = np.asarray(image)[:, :, ::-1].copy()
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise InspectError('MEDIA_INVALID') from error
    detector, tool = create_detector()
    try:
        boxes, weights = detector.detectMultiScale(bgr, **_PARAMETERS)
        if len(boxes) != len(weights):
            raise ValueError('框与分数数量不一致')
        detections = []
        for box, weight in zip(boxes, weights):
            x, y, w, h = (int(value) for value in box)
            if not (x >= 0 and y >= 0 and w > 0 and h > 0 and x+w <= 1280 and y+h <= 960
                    and math.isfinite(float(weight))):
                raise ValueError('检测框或分数无效')
            detections.append({'class': 'person', 'xywh': [x, y, w, h], 'svm_score': float(weight)})
        return {key: reference[key] for key in _MEDIA_FIELDS} | {
            'tool': tool, 'detections': detections, 'detection_cnt': len(detections)}
    except Exception as error:
        raise InspectError('DETECTION_FAILED') from error
