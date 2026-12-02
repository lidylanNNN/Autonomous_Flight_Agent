'''检测工作进程的启动、超时与回收。'''
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, cast

from perception.contracts.inspection_model import _BUDGET_S, InspectError


class InspectionWorker:
    '''持有一个限时检测子进程，异常时终止并回收。'''

    def __init__(self, photo_root: Path, logger: Any) -> None:
        '''由检测 Node 创建并持有，共享同一工作进程状态。'''
        self.photo_root, self.logger = photo_root, logger
        self._worker: subprocess.Popen[str] | None = None

    def run_worker(self, reference: dict[str, Any]) -> dict[str, Any]:
        '''启动并限时等待一次检测；超时或异常均终止并回收子进程。'''
        deadline = time.monotonic() + _BUDGET_S
        try:
            self._worker = subprocess.Popen(
                [sys.executable, '-m', 'perception.entrypoints.inspect_worker', '--photo-root', str(self.photo_root)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        except OSError as error:
            raise InspectError('DETECTOR_UNAVAILABLE') from error
        try:
            stdout, stderr = self._worker.communicate(
                json.dumps(reference), timeout=max(0, deadline-time.monotonic()))
            if time.monotonic() >= deadline:
                raise InspectError('DETECTION_TIMEOUT')
            if self._worker.returncode:
                self.logger.error(stderr)
                raise InspectError('DETECTION_FAILED')
            return cast(dict[str, Any], json.loads(stdout))
        except subprocess.TimeoutExpired as error:
            raise InspectError('DETECTION_TIMEOUT') from error
        except (ValueError, TypeError) as error:
            raise InspectError('DETECTION_FAILED') from error
        finally:
            if self._worker.poll() is None:
                self._worker.kill()
                try:
                    self._worker.communicate(timeout=1)
                except subprocess.TimeoutExpired:
                    self.logger.error('检测子进程未能回收，服务保持忙状态，请停止服务')
