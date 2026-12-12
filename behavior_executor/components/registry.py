'''飞行动作执行规格及 Agent 使用的结构化动作描述。'''

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from os import getenv
from types import MappingProxyType
from typing import Any

from vehicle.contracts.skill_model import (
    GoToArgs,
    GoToGeographicArgs,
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
        description=(
            '飞往地图候选的 WGS84 经纬度；latitude_deg/longitude_deg 直接使用查询结果，'
            '不要自行换算 north/east。导航使用实际 PX4 局部参考转换为米制目标后经 Safety 批准。'
            'altitude_m 为局部正高度，不是海拔；不保证自动选出屋顶视点。'
            if spec.name is SkillName.GOTO else spec.description),
        args_schema=GoToGeographicArgs.model_json_schema() if spec.name is SkillName.GOTO else spec.args_schema,
    ) for spec in _SKILL_SPECS),
    AtomicActionSpec(
        name='resolve_poi',
        description=(
            '查询独立地图模块的本地地点目录，支持常用名称、简称及可选 area 区域上下文。'
            '保留用户原意，不要求用户提供目录全名、括号编号或内部 ID。'
            'AMBIGUOUS（即使一个候选）先用 WAIT_USER 展示候选并询问；'
            '用户按序号或名称确认后，用候选 place_id 再查。NOT_FOUND 时询问有用的名称或区域线索，'
            '说明目录覆盖有限；不反复要求精确全名，不猜坐标。UNIQUE 不代表飞行批准。'
        ),
        args_schema={
            'type': 'object', 'properties': {
                'query': {'type': 'string'}, 'place_id': {'type': 'string'}, 'area': {'type': 'string'}},
            'oneOf': [{'required': ['query'], 'not': {'required': ['place_id']}},
                      {'required': ['place_id'], 'not': {'required': ['query']}}],
            'additionalProperties': False,
        },
        output_description=(
            'source (resolve_poi_server), query, status, catalog_sha256, attribution, license_url, '
            'candidates, candidate_cnt, error_code, message. '
            'Only UNIQUE returns success=true. AMBIGUOUS and NOT_FOUND are business results, '
            'ERROR is a query failure. Candidates contain match_method, matched_names, place_id and WGS84 latitude_deg/longitude_deg; '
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

INSPECT_TARGET_CAPTURE_CNT = 8
# 每轮最多 25 秒采集和 30 秒 HTTP 等待，额外预留 ROS 与文件处理时间。
INSPECT_TARGET_RESPONSE_TIMEOUT_S = 480.0

_INSPECT_TARGET = AtomicActionSpec(
    name='inspect_target',
    description='到点后观察指定语义区域，提供区域相对当前机身的方向（target_relative_direction，如右前下方）。'
                '初始云台俯仰角为负表示向下。工具可自行转动云台补拍。',
    args_schema={
        'type': 'object', 'additionalProperties': False,
        'required': ['target', 'target_relative_direction', 'check', 'initial_pitch_deg'],
        'properties': {
            'target': {'type': 'string', 'minLength': 1, 'maxLength': 200,
                       'description': '要观察的语义区域，例如 University Hall 楼顶入口附近。'},
            'target_relative_direction': {
                'type': 'string', 'minLength': 1, 'maxLength': 200,
                'description': '目标区域相对当前机身的方向。机头为前、机身右侧为右、机腹为下。'
                               '使用右前下方、正下方等自然语言。方向无法由现有观测确定时，注明未知和原因。',
            },
            'check': {'type': 'string', 'minLength': 1, 'maxLength': 300},
            'initial_pitch_deg': {'type': 'number', 'minimum': -85, 'maximum': 0},
            'scan_id': {'type': 'string', 'minLength': 36, 'maxLength': 36,
                        'description': '继续换机位前的扫描时，传入该次扫描返回的 scan_id。'},
        },
    },
    output_description='result 包含证据和盲区；rounds 保存本次调用的逐轮照片。'
                       '按 stop_reason 决定下一步：FOUND 已检出；NOT_FOUND 已扫完整个区域且未检出；'
                       'CAPTURE_LIMIT_REACHED 表示额度已用尽、扫描未完成。此时结束观察并如实报告，'
                       '不得再派发 goto 换位或调用 inspect_target 续拍。'
                       'MOVE_POSITION 表示覆盖不足，先提出 goto 到不同坐标的观察点，'
                       '重复原航点无法补足覆盖。按原流程确认并换位后，'
                       '使用原目标、原检查问题和返回的 scan_id 续拍，沿用剩余拍摄次数。'
                       '已给定返航任务时，在扫描结束后执行返航。',
)
_GIMBAL_TASK = getenv('FLIGHT_PURDUE_GIMBAL_TASK') == '1'
ATOMIC_ACTION_REGISTRY: Mapping[str, AtomicActionSpec] = MappingProxyType(
    {spec.name: spec for spec in _ATOMIC_ACTION_SPECS + ((_INSPECT_TARGET,) if _GIMBAL_TASK else ())
     if not (_GIMBAL_TASK and spec.name in {'capture_photo', 'inspect_image'})}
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
