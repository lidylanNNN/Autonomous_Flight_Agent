'''云台任务配置专用的 ROS 目标检查服务。'''
from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path
from typing import Any
from uuid import uuid4

import rclpy
from pydantic import BaseModel, ConfigDict, Field
from rclpy.node import Node
from rosllm_srvs.srv import AtomicAction

from agent.components.llm_budget import BudgetError
from agent.components.llm_provider import _LLMError
from behavior_executor.components.registry import INSPECT_TARGET_CAPTURE_CNT
from perception.entrypoints.inspect_target import _capture_simulation_view, inspect_target
from tracing import TraceRecorder

class InspectionRequest(BaseModel):
    '''ROS 请求不能指定输出路径或飞行动作。'''

    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)
    target: str = Field(min_length=1, max_length=200)
    target_relative_direction: str = Field(min_length=1, max_length=200)
    check: str = Field(min_length=1, max_length=300)
    initial_pitch_deg: float = Field(ge=-85, le=0, allow_inf_nan=False)
    scan_id: str | None = Field(default=None, min_length=36, max_length=36)


def main() -> None:
    '''只为显式 Purdue 云台任务装配一个串行检查服务。'''
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--photo-root', type=Path, required=True)
    args = parser.parse_args()
    if os.getenv('FLIGHT_PURDUE_GIMBAL_TASK') != '1' or os.getenv('GZ_PARTITION') != 'afa_purdue_views':
        parser.error('需要显式启用 Purdue 云台任务')
    root = args.photo_root.resolve(strict=True)
    recorder = TraceRecorder(root.parent / 'inspect_target.jsonl')
    rclpy.init()
    node = Node('inspect_target_server')
    pending_scan: tuple[str, str, str, list[dict[str, Any]]] | None = None

    def handle(request: AtomicAction.Request, response: AtomicAction.Response) -> AtomicAction.Response:
        '''逐轮转动云台、等新帧并推理，保留每次拍摄结果。'''
        nonlocal pending_scan
        rounds: list[dict[str, Any]] = []
        output: dict[str, Any] = {'source': 'inspect_target_server', 'error_code': None, 'rounds': rounds}
        inspection_id = str(uuid4())
        query = None
        stage = 'request_validation'
        try:
            query = InspectionRequest.model_validate_json(request.input)
            earlier_observations: list[dict[str, Any]] = []
            scan_id = inspection_id
            if query.scan_id is not None:
                if pending_scan is None or pending_scan[:3] != (query.scan_id, query.target, query.check):
                    raise ValueError('Unknown scan or changed scan target')
                scan_id, _, _, earlier_observations = pending_scan
            pending_scan = None
            output.update(scan_id=scan_id, remaining_capture_cnt=INSPECT_TARGET_CAPTURE_CNT - len(earlier_observations))
            pitch_deg, yaw_deg = query.initial_pitch_deg, 0.0
            for round_index in range(len(earlier_observations) + 1, INSPECT_TARGET_CAPTURE_CNT + 1):
                photo_id = inspection_id if not rounds else str(uuid4())
                observation = {'round_index': round_index, 'requested_pitch_deg': pitch_deg,
                               'requested_yaw_deg': yaw_deg}
                rounds.append(observation)
                stage = 'capture'
                output.pop('result', None)
                image, acquisition = _capture_simulation_view(pitch_deg, root / photo_id, yaw_deg=yaw_deg)
                info: dict[str, Any] = {}
                observation.update(photo_id=photo_id, image_path=str(image), acquisition=acquisition, model_info=info)
                output.update(photo_id=photo_id, image_path=str(image), acquisition=acquisition, model_info=info)
                output['remaining_capture_cnt'] = INSPECT_TARGET_CAPTURE_CNT - round_index
                stage = 'model_inference'
                result = inspect_target(
                    query.target, query.check, image.read_bytes(), info,
                    target_relative_direction=query.target_relative_direction,
                    camera_angles={'pitch_deg': acquisition['measured_pitch_deg'],
                                   'yaw_deg': acquisition['measured_yaw_deg']},
                    earlier_observations=earlier_observations.copy(),
                )
                decision = result.model_dump()
                if result.decision == 'TURN_CAMERA' and round_index < INSPECT_TARGET_CAPTURE_CNT:
                    pitch_delta, yaw_delta = result.pitch_delta_deg, result.yaw_delta_deg
                    assert pitch_delta is not None and yaw_delta is not None
                    next_pitch = (min(0.0, max(-85.0, acquisition['measured_pitch_deg'] + pitch_delta))
                                  if pitch_delta else pitch_deg)
                    next_yaw = (min(60.0, max(-60.0, acquisition['measured_yaw_deg'] + yaw_delta))
                                if yaw_delta else yaw_deg)
                    if (next_pitch, next_yaw) == (pitch_deg, yaw_deg):
                        observation['camera_turn_blocked'] = True
                        decision.update(decision='MOVE_POSITION', pitch_delta_deg=None, yaw_delta_deg=None)
                    pitch_deg, yaw_deg = next_pitch, next_yaw
                observation['result'] = output['result'] = decision
                earlier_observations.append({
                    'round_index': round_index, 'finding': result.finding,
                    'evidence': result.evidence, 'unverified_regions': result.unverified_regions,
                })
                if result.decision in {'FOUND', 'NOT_FOUND'}:
                    output['stop_reason'] = result.decision
                    break
                if round_index == INSPECT_TARGET_CAPTURE_CNT:
                    output['stop_reason'] = 'CAPTURE_LIMIT_REACHED'
                    break
                if decision['decision'] == 'MOVE_POSITION':
                    pending_scan = (scan_id, query.target, query.check, earlier_observations)
                    output['stop_reason'] = 'MOVE_POSITION'
                    if observation.get('camera_turn_blocked'):
                        output['move_reason'] = 'GIMBAL_LIMIT_REACHED'
                    break
        except (_LLMError, BudgetError) as error:
            output['error_code'] = str(error)
        except (OSError, ValueError, subprocess.SubprocessError):
            output['error_code'] = 'INSPECTION_FAILED'
        response.success = output['error_code'] is None
        response.output = json.dumps(output, ensure_ascii=False, allow_nan=False)
        try:
            recorder.record_target_inspection({
                'inspection_id': inspection_id,
                'request': query.model_dump(mode='json') if query is not None else None,
                'success': response.success,
                'failed_stage': None if response.success else stage,
                'output': output,
            })
        except OSError as error:
            node.get_logger().error(f'检查 Trace 写入失败 inspection_id={inspection_id}: {error}')
        return response

    node.create_service(AtomicAction, 'inspect_target', handle)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
