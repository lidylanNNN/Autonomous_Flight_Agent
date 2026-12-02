'''核对来自前项拍照的文件引用。'''
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast
from uuid import UUID

from perception.contracts.inspection_model import _MEDIA_FIELDS, InspectError


def parse_reference(text: str) -> dict[str, Any]:
    '''只接受拍照成功响应的引用，不搜索历史图片。'''
    try:
        reference = json.loads(text)
        if reference['source'] != 'capture_photo_server' or reference['error_code'] is not None:
            raise ValueError('不是拍照成功响应')
        if not all(isinstance(reference[key], str) and reference[key] for key in _MEDIA_FIELDS):
            raise ValueError('缺少媒体引用')
        if str(UUID(reference['photo_id'])) != reference['photo_id']:
            raise ValueError('无效照片 UUID')
        if (len(reference['sha256']) != 64 or
                any(value not in '0123456789abcdefABCDEF' for value in reference['sha256'])):
            raise ValueError('无效哈希')
        if not all(Path(reference[key]).is_absolute() for key in ('image_path', 'metadata_path')):
            raise ValueError('路径必须是绝对路径')
        return cast(dict[str, Any], reference)
    except (ValueError, TypeError, KeyError) as error:
        raise InspectError('INVALID_PREV_OUTPUT') from error
