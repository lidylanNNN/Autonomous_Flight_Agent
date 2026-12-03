'''飞行动作执行规格及 Agent 使用的结构化动作描述。'''

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from vehicle.contracts.skill_model import (
    GoToArgs,
    HoldArgs,
    LandArgs,
    RTLArgs,
    SkillAuthority,
    SkillName,
    SkillSpec,
    TakeoffArgs,
)


@dataclass(frozen=True)
class AtomicActionSpec:
    '''供 Agent 生成工具说明，不作为飞行权限或执行凭证。'''

    name: str
    description: str
    args_schema: dict[str, Any]
    output_description: str = ''


_SKILL_SPECS = (
    SkillSpec(
        name=SkillName.TAKEOFF,
        description='起飞到指定的正数目标高度。',
        args_schema=TakeoffArgs.model_json_schema(),
        required_state=('fresh_world_state', 'runtime_healthy', 'landed'),
        authority=SkillAuthority.SAFETY_APPROVAL_REQUIRED,
        timeout_s=30.0,
    ),
    SkillSpec(
        name=SkillName.GOTO,
        description='在 NED 局部坐标系中飞往指定目标。',
        args_schema=GoToArgs.model_json_schema(),
        required_state=('fresh_world_state', 'runtime_healthy', 'airborne', 'position_valid'),
        authority=SkillAuthority.SAFETY_APPROVAL_REQUIRED,
        timeout_s=60.0,
    ),
    SkillSpec(
        name=SkillName.HOLD,
        description='保持当前位置指定的有限时长。',
        # 公开服务要求有限时长；内部 HoldArgs 仍保留 None/缺省的历史执行语义。
        args_schema={
            **HoldArgs.model_json_schema(),
            'description': '保持当前位置指定的有限时长。',
            'properties': {
                'duration_s': {
                    'type': 'number', 'exclusiveMinimum': 0,
                    'description': '必须为有限正数秒，不允许省略、null 或布尔值。',
                },
            },
            'required': ['duration_s'],
        },
        required_state=('fresh_world_state', 'runtime_healthy', 'airborne', 'position_valid'),
        authority=SkillAuthority.SAFETY_APPROVAL_REQUIRED,
        timeout_s=30.0,
    ),
    SkillSpec(
        name=SkillName.RTL,
        description='返航到 Home 并自动降落，确认已落地且上锁后返回成功；成功后无需再调用 land。',
        args_schema=RTLArgs.model_json_schema(),
        required_state=('fresh_world_state', 'runtime_healthy', 'home_valid'),
        authority=SkillAuthority.SAFETY_APPROVAL_REQUIRED,
        timeout_s=120.0,
    ),
    SkillSpec(
        name=SkillName.LAND,
        description='调用 PX4 的确定性降落行为。',
        args_schema=LandArgs.model_json_schema(),
        required_state=('fresh_world_state', 'runtime_healthy', 'position_valid'),
        authority=SkillAuthority.SAFETY_APPROVAL_REQUIRED,
        timeout_s=90.0,
    ),
)

SKILL_REGISTRY: Mapping[SkillName, SkillSpec] = MappingProxyType(
    {spec.name: spec for spec in _SKILL_SPECS}
)

_ATOMIC_ACTION_SPECS = (
    *(AtomicActionSpec(
        name=spec.name.value,
        description=spec.description,
        args_schema=spec.args_schema,
    ) for spec in _SKILL_SPECS),
    AtomicActionSpec(
        name='resolve_poi',
        description=(
            '按名称查询独立地图模块的本地地点目录。只输入 query，不指定坐标或路径。 '
            '目录按地点全名精确匹配，不做模糊搜索。query 保留用户提供的地点本名、括号和原语言；'
            '不要把所在城市、机构或国家等上下文追加到地点名称，也不要自行翻译或扩写名称。 '
            '唯一候选不代表飞行批准；未找到或存在同名候选时停止，不猜测坐标。'
        ),
        args_schema={
            'type': 'object', 'properties': {'query': {'type': 'string'}},
            'required': ['query'], 'additionalProperties': False,
        },
        output_description=(
            'source (resolve_poi_server), query, status, catalog_sha256, attribution, license_url, '
            'candidates, candidate_cnt, error_code, message. '
            'Only UNIQUE returns success=true. AMBIGUOUS and NOT_FOUND are business results, '
            'ERROR is a query failure. Candidates contain place_id and WGS84 latitude_deg/longitude_deg; '
            'unknown building_height_m and roof_geometry are null. Do not invent flight coordinates.'
        ),
    ),
    AtomicActionSpec(
        name='capture_photo',
        description=(
            '保存请求后的一张新照片及相机、时间和实测位置。 '
            '不移动飞机，不做目标检测，不解析 prev_output。 '
            '只能输入空对象，不能指定路径、图片 ID、坐标或等待时长。'
        ),
        args_schema={'type': 'object', 'properties': {}, 'additionalProperties': False},
        output_description=(
            'source (capture_photo_server), '
            'photo_id, image_path, metadata_path, sha256, error_code, message. '
            'success=true means a new PNG and metadata JSON were saved and read back; '
            'paths are absolute and sha256 identifies the PNG. '
            'On failure success=false, error_code reports the cause and file references are null. '
            'Photo success does not mean detection or flight task success.'
        ),
    ),
    AtomicActionSpec(
        name='inspect_image',
        description=(
            '检测紧邻前一项 capture_photo 保存的新照片中的人物。 '
            '必须紧接 capture_photo，执行器会把拍照 output 原样放入 prev_output。 '
            '只输入 target_class=person；不得预填照片 ID、路径、哈希或 prev_output，'
            '不得检测旧照片或将其他动作放在拍照与检测之间。'
        ),
        args_schema={
            'type': 'object',
            'properties': {'target_class': {'type': 'string', 'enum': ['person']}},
            'required': ['target_class'],
            'additionalProperties': False,
        },
        output_description=(
            'source (inspect_image_server), photo_id, image_path, metadata_path, sha256, '
            'target_class, tool, detections, detection_cnt, error_code, message. '
            'success=true means the preceding photo was verified and detection completed; '
            'detections=[] and detection_cnt=0 mean no person detected in this image, not a tool failure. '
            'Each detection has class, xywh (original image pixels), svm_score (not a probability). '
            'On failure success=false, error_code reports the cause and media/detection fields are null. '
            'Detection success does not mean flight task success.'
        ),
    ),
)

ATOMIC_ACTION_REGISTRY: Mapping[str, AtomicActionSpec] = MappingProxyType(
    {spec.name: spec for spec in _ATOMIC_ACTION_SPECS}
)


def get_atomic_action_spec(name: str) -> AtomicActionSpec:
    '''返回模型可用的动作描述；未知名称抛出 KeyError。'''

    return ATOMIC_ACTION_REGISTRY[name]


def get_skill_spec(name: SkillName) -> SkillSpec:
    '''返回指定 Skill 的 Registry 定义。'''

    return SKILL_REGISTRY[name]


def list_skill_specs() -> tuple[SkillSpec, ...]:
    '''按稳定的 V1 顺序返回全部 Skill 定义。'''

    return _SKILL_SPECS
