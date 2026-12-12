'''对已有照片或 Purdue 仿真新帧做一次目标检查。'''
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Literal
from urllib.error import URLError

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from agent.components.llm_budget import BudgetError
from agent.components.llm_provider import _LLMError, _request_completion

_MAX_PNG_BYTES = 8 * 1024 * 1024


class TargetInspection(BaseModel):
    '''视觉模型对当前照片的判断，角度仅用于提出复看建议。'''

    model_config = ConfigDict(extra='forbid', strict=True)
    decision: Literal['FOUND', 'NOT_FOUND', 'TURN_CAMERA', 'MOVE_POSITION']
    finding: str = Field(min_length=1, max_length=400)
    evidence: list[str] = Field(max_length=5)
    unverified_regions: list[str] = Field(max_length=5)
    yaw_delta_deg: float | None = Field(ge=-30, le=30, allow_inf_nan=False)
    pitch_delta_deg: float | None = Field(ge=-30, le=30, allow_inf_nan=False)

    @model_validator(mode='after')
    def validate_decision(self) -> TargetInspection:
        '''确保非云台建议不带角度，充分结论有画面依据。'''
        angles = self.yaw_delta_deg, self.pitch_delta_deg
        if self.decision == 'TURN_CAMERA':
            if any(angle is None for angle in angles) or not any(angles):
                raise ValueError('TURN_CAMERA needs two angles and a nonzero suggested change')
        elif any(angle is not None for angle in angles):
            raise ValueError('Only TURN_CAMERA permits angle suggestions')
        if self.decision in {'FOUND', 'NOT_FOUND'} and not any(item.strip() for item in self.evidence):
            raise ValueError('A final finding needs visible evidence')
        if self.decision == 'NOT_FOUND' and self.unverified_regions:
            raise ValueError('NOT_FOUND requires coverage of the entire target region')
        return self


def main() -> int:
    '''读取指定 PNG 或先执行仿真初始俯仰，再输出检查结果。'''
    parser = argparse.ArgumentParser(description=__doc__)
    images = parser.add_mutually_exclusive_group(required=True)
    images.add_argument('--image', type=Path)
    images.add_argument('--initial-pitch-deg', type=float)
    parser.add_argument('--capture-dir', type=Path)
    parser.add_argument('--target', required=True)
    parser.add_argument('--check', required=True)
    args = parser.parse_args()
    if (args.initial_pitch_deg is None) != (args.capture_dir is None):
        parser.error('--initial-pitch-deg 和 --capture-dir 必须一起使用')
    if not args.target.strip() or not args.check.strip():
        parser.error('目标和检查问题不能为空')
    info: dict[str, Any] = {}
    acquisition: dict[str, Any] | None = None
    try:
        image_path = args.image
        if image_path is None:
            image_path, acquisition = _capture_simulation_view(args.initial_pitch_deg, args.capture_dir)
        with image_path.open('rb') as image:
            pixels = image.read(_MAX_PNG_BYTES + 1)
        result = inspect_target(args.target, args.check, pixels, info)
    except (_LLMError, BudgetError) as error:
        print(json.dumps({'error': str(error)}), file=sys.stderr)
        return 1
    except (OSError, URLError, ValueError, subprocess.SubprocessError):
        print(json.dumps({'error': 'INSPECTION_FAILED'}), file=sys.stderr)
        return 1
    output = {'result': result.model_dump(), 'model_info': info}
    if acquisition is not None:
        output['acquisition'] = acquisition
    print(json.dumps(output, ensure_ascii=False))
    return 0


def _capture_simulation_view(
    pitch_deg: float, folder: Path, *, yaw_deg: float | None = None,
) -> tuple[Path, dict[str, Any]]:
    '''经显式仿真入口取得到位后图像，失败时不调用模型。'''
    script = Path(__file__).resolve().parents[2] / 'simulation/scripts/capture_purdue_gimbal_view.py'
    command = [
        '/usr/bin/python3', str(script), '--pitch-deg', str(pitch_deg), '--output-dir', str(folder),
    ]
    if yaw_deg is not None:
        command.extend(['--yaw-deg', str(yaw_deg)])
    completed = subprocess.run(command, check=False, capture_output=True, text=True, timeout=25)
    if completed.returncode:
        raise _LLMError('INSPECTION_GIMBAL_CAPTURE_FAILED')
    return folder / 'camera.png', json.loads(completed.stdout)


def inspect_target(
    target: str, check: str, image_png: bytes, info: dict[str, Any], *,
    target_relative_direction: str | None = None, camera_angles: dict[str, float] | None = None,
    earlier_observations: list[dict[str, Any]] | None = None,
) -> TargetInspection:
    '''让模型根据单帧返回证据和建议，再校验返回结构。'''
    if not target.strip() or not check.strip():
        raise ValueError('Target and check must be nonempty')
    context: dict[str, Any] = {'target': target, 'check': check}
    if target_relative_direction is not None:
        context['target_relative_direction'] = target_relative_direction
        context['camera_angles'] = camera_angles
    if earlier_observations:
        context['earlier_observations'] = earlier_observations
    prompt = (
        '根据这一张图检查目标。只输出符合以下 JSON Schema 的 JSON 对象。'
        '本张图清晰检出检查问题指定的对象时用 FOUND，并写出可见证据。'
        '结合此前观察与本张照片，只有目标区域已全部清晰覆盖且未检出时才用 NOT_FOUND，'
        '此时 unverified_regions 必须为空。无法判断时列出尚未覆盖或看不清的区域。'
        '如果通过转动云台有望补看，使用 TURN_CAMERA 并给出建议相对角度，'
        '偏航正值表示右转，俯仰正值表示抬高，两轴单次建议范围均为正负30度。'
        '建议是试拍值。如果转动无法补足覆盖、遇到遮挡或画面细节不足，用 MOVE_POSITION，'
        '在 finding 说明需要换机位的原因，不提供飞行坐标。非 TURN_CAMERA 的角度字段必须为 null。\n'
        '如提供目标相对方向和实测云台角度，以机头为前、机身右侧为右、机腹为下。'
        '相对方向用于寻找目标，只有照片内容可作为检查结论的证据。\n'
        f'{json.dumps(TargetInspection.model_json_schema(), ensure_ascii=False)}\n'
        f'{json.dumps(context, ensure_ascii=False)}'
    )
    response = _request_completion(prompt, info, image_png=image_png)
    try:
        return TargetInspection.model_validate_json(response)
    except ValidationError as error:
        raise _LLMError('INSPECTION_INVALID_RESPONSE') from error


if __name__ == '__main__':
    raise SystemExit(main())
