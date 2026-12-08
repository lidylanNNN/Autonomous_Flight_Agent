'''M3 Flight Skill contract tests.'''

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from behavior_executor.components.registry import (
    SKILL_REGISTRY,
    AtomicActionSpec,
    get_atomic_action_spec,
    get_skill_spec,
    list_skill_specs,
)
from vehicle.contracts.flight_execution_protocol import FlightExecutionBackendProtocol
from vehicle.contracts.skill_model import (
    ApprovedSkillCommand,
    GoToArgs,
    GoToGeographicArgs,
    HoldArgs,
    LandArgs,
    SkillExecutionStatus,
    SkillName,
    SkillResult,
    TakeoffArgs,
    skill_result_duration_s,
)
from vehicle.contracts.world_state_model import WorldState


def test_temp_action_descriptions_preserve_flight_execution_boundary() -> None:
    '''统一工具描述不能把感知工具注册成飞行动作，也不能改写原飞行参数。'''
    for spec in list_skill_specs():
        action_spec = get_atomic_action_spec(spec.name.value)
        assert isinstance(action_spec, AtomicActionSpec)
        assert action_spec.name == spec.name.value
        assert action_spec.description == spec.description if spec.name is not SkillName.GOTO else 'WGS84' in action_spec.description
        assert action_spec.args_schema == (GoToGeographicArgs.model_json_schema() if spec.name is SkillName.GOTO else spec.args_schema)
        assert get_skill_spec(spec.name) is spec
    action_spec = get_atomic_action_spec('capture_photo')
    assert isinstance(action_spec, AtomicActionSpec)
    assert action_spec.args_schema == {
        'type': 'object', 'properties': {}, 'additionalProperties': False,
    }
    assert action_spec.output_description
    assert 'capture_photo' not in SKILL_REGISTRY
    with pytest.raises(ValueError):
        SkillName('capture_photo')
    action_spec = get_atomic_action_spec('inspect_image')
    assert action_spec.args_schema['additionalProperties'] is False
    assert set(action_spec.args_schema['properties']) == {'target_class'}
    assert 'inspect_image' not in SKILL_REGISTRY
    with pytest.raises(ValueError):
        SkillName('inspect_image')
    with pytest.raises(KeyError):
        get_atomic_action_spec('unknown_action')


def make_success_result() -> SkillResult:
    '''构造稳定的成功结果。'''

    started_at = datetime(2026, 9, 18, tzinfo=UTC)
    return SkillResult(
        execution_id='exec-1',
        proposal_id='proposal-1',
        skill_name=SkillName.TAKEOFF,
        status=SkillExecutionStatus.SUCCEEDED,
        px4_ack='ACCEPTED',
        started_at=started_at,
        ended_at=started_at + timedelta(seconds=3),
        start_state_id='state-1',
        end_state_id='state-2',
        failure_code=None,
    )


def test_approved_command_parses_arguments_from_skill_name() -> None:
    '''验证 JSON 输入会恢复为对应 Skill 的强类型参数。'''

    command = ApprovedSkillCommand.model_validate(
        {
            'execution_id': 'exec-1',
            'proposal_id': 'proposal-1',
            'decision_id': 'decision-1',
            'skill_name': 'goto',
            'arguments': {
                'north_m': 10.0,
                'east_m': -2.0,
                'altitude_m': 15.0,
                'acceptance_radius_m': 1.5,
            },
            'timeout_s': 60.0,
            'approved_state_id': 'state-1',
        }
    )

    assert command.skill_name is SkillName.GOTO
    assert isinstance(command.arguments, GoToArgs)
    assert command.arguments.north_m == 10.0


def test_parameterless_skills_keep_distinct_argument_types() -> None:
    '''验证空参数的 Land 不会被误解析成 RTL。'''

    command = ApprovedSkillCommand.model_validate(
        {
            'execution_id': 'exec-2',
            'proposal_id': 'proposal-2',
            'decision_id': 'decision-2',
            'skill_name': 'land',
            'arguments': {},
            'timeout_s': 90.0,
            'approved_state_id': 'state-2',
        }
    )

    assert isinstance(command.arguments, LandArgs)


def test_skill_arguments_reject_wrong_shape_and_unsafe_numbers() -> None:
    '''验证参数模型拒绝错字段、非正高度和无穷数。'''

    with pytest.raises(ValidationError):
        TakeoffArgs(target_altitude_m=0.0)
    with pytest.raises(ValidationError):
        TakeoffArgs(target_altitude_m=float('inf'))
    with pytest.raises(ValidationError):
        ApprovedSkillCommand.model_validate(
            {
                'execution_id': 'exec-1',
                'proposal_id': 'proposal-1',
                'decision_id': 'decision-1',
                'skill_name': 'takeoff',
                'arguments': {'north_m': 10.0},
                'timeout_s': 30.0,
                'approved_state_id': 'state-1',
            }
        )


def test_skill_result_enforces_terminal_status_contract() -> None:
    '''验证成功结果不带失败码，非成功结果必须带失败码。'''

    successful = make_success_result()
    assert skill_result_duration_s(successful) == 3.0

    with pytest.raises(ValidationError, match='must not include failure_code'):
        SkillResult.model_validate(
            make_success_result().model_dump() | {'failure_code': 'UNEXPECTED'}
        )
    with pytest.raises(ValidationError, match='requires failure_code'):
        SkillResult.model_validate(
            make_success_result().model_dump()
            | {'status': SkillExecutionStatus.TIMED_OUT, 'failure_code': None}
        )


def test_skill_result_rejects_reversed_or_naive_timestamps() -> None:
    '''验证结果拒绝倒序时间和无时区时间。'''

    successful = make_success_result()
    with pytest.raises(ValidationError, match='earlier'):
        SkillResult.model_validate(
            successful.model_dump()
            | {'ended_at': successful.started_at - timedelta(milliseconds=1)}
        )
    with pytest.raises(ValidationError, match='timezone'):
        SkillResult.model_validate(
            successful.model_dump()
            | {
                'started_at': datetime(2026, 9, 18),  # noqa: DTZ001
                'ended_at': datetime(2026, 9, 18),  # noqa: DTZ001
            }
        )


def test_registry_contains_exact_v1_skills_with_approval_boundary() -> None:
    '''验证 Registry 稳定暴露五个 V1 Skill 和参数 Schema。'''

    assert tuple(SKILL_REGISTRY) == tuple(SkillName)
    assert tuple(spec.name for spec in list_skill_specs()) == tuple(SkillName)
    assert SKILL_REGISTRY[SkillName.TAKEOFF].args_schema['additionalProperties'] is False
    assert all(
        spec.authority.value == 'safety_approval_required'
        for spec in SKILL_REGISTRY.values()
    )


def test_flight_backend_protocol_is_structural() -> None:
    '''验证 Mock 与 PX4 Adapter 可通过同一结构化接口接入。'''

    class BackendDouble:
        '''仅用于 Protocol 结构检查的测试替身。'''

        async def get_world_state(self) -> WorldState:
            '''实现状态读取签名。'''

            raise NotImplementedError

        async def execute(self, command: ApprovedSkillCommand) -> SkillResult:
            '''实现执行签名。'''

            raise NotImplementedError

        async def cancel(self, execution_id: str) -> None:
            '''实现取消签名。'''

            raise NotImplementedError

    assert isinstance(BackendDouble(), FlightExecutionBackendProtocol)


def test_registry_hold_describes_finite_public_service_without_changing_internal_args() -> None:
    '''检查公开 hold 的有限时长描述，同时保留内部模型可选时长语义。'''
    spec = SKILL_REGISTRY[SkillName.HOLD]
    assert spec.description == '保持当前位置指定的有限时长。'
    assert spec.args_schema['required'] == ['duration_s']
    assert spec.args_schema['additionalProperties'] is False
    assert spec.args_schema['properties']['duration_s']['type'] == 'number'
    assert spec.args_schema['properties']['duration_s']['exclusiveMinimum'] == 0
    assert 'anyOf' not in spec.args_schema['properties']['duration_s']
    assert HoldArgs().duration_s is None
    assert HoldArgs(duration_s=None).duration_s is None
