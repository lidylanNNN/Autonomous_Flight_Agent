'''冻结的 OpenCV HOG 检测器与参数。'''
from __future__ import annotations

import hashlib
from typing import Any

from perception.contracts.inspection_model import InspectError

_COEFFICIENTS_SHA256 = 'cb2198952eaa5bc7e43d950b9f2aa1966528063c7295c7262133e7fa0d3d564c'
_PARAMETERS = {'hitThreshold': 0, 'winStride': [8, 8], 'padding': [8, 8], 'scale': 1.05,
               'groupThreshold': 2, 'useMeanshiftGrouping': False}

def create_detector() -> tuple[Any, dict[str, Any]]:
    '''构建已冻结的真实 CPU 检测器并核对版本及内置系数。'''
    try:
        import cv2
        cv2.setNumThreads(1)
        coefficients = cv2.HOGDescriptor_getDefaultPeopleDetector()
        digest = hashlib.sha256(coefficients.tobytes()).hexdigest()
        if cv2.__version__ != '4.6.0' or digest != _COEFFICIENTS_SHA256:
            raise ValueError('工具版本或系数与 T01c 不一致')
        detector = cv2.HOGDescriptor()
        detector.setSVMDetector(coefficients)
        return detector, {'name': 'opencv_hog_default_people', 'opencv_version': cv2.__version__,
                          'coefficients_sha256': digest, 'device': 'CPU', 'opencv_thread_cnt': 1,
                          'parameters': _PARAMETERS}
    except Exception as error:
        raise InspectError('DETECTOR_UNAVAILABLE') from error
