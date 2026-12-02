'''Safety Supervisor 首批装配测试。'''

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from evaluation.harness.mocks import MockFlightExecutionBackend
from safety.components.supervisor import SafetySupervisor
from safety.contracts.constraints import MissionConstraints, NedGeofence
from safety.contracts.proposal_model import AtomicActionProposal
from safety.contracts.safety_model import (
    ControlAuthority,
    SafetyDecision,
    SafetyDecisionType,
    SafetyReasonCode,
)
from safety.workflows.execution_gate import SafetyExecutionGate
from tracing import TraceRecorder, TraceReplay
from vehicle.contracts.px4_parameter_error import Px4ParameterReadError
from vehicle.contracts.skill_model import SkillExecutionStatus, SkillName, TakeoffArgs
from vehicle.contracts.world_state_model import (
    GlobalPosition,
    Vector3,
    WorldState,
    WorldStateFreshness,
)

_NOW = datetime(2026, 10, 12, tzinfo=UTC)


class FakeSpeedSource:
    '''在单测中模拟已校验的飞控限速来源。'''

    def __init__(self, value: float = 8.0, error: Exception | None = None) -> None:
        '''配置读数或注入读取错误。'''

        self.value = value
        self.error = error
        self.calls: list[float] = []

    async def read_validated_speed_limit(self, *, max_age_s: float) -> float:
        '''记录读取时设置的有效期并返回配置结果。'''

        self.calls.append(max_age_s)
        if self.error is not None:
            raise self.error
        return self.value


    async def read_validated_speed_limit_reading(self, *, max_age_s: float):
        return SimpleNamespace(value=await self.read_validated_speed_limit(max_age_s=max_age_s),
                               received_at=_NOW)


async def test_temp_evaluate(test_input_supervisor, test_input_proposal, test_input_constraints,
                             test_input_state, test_input_authority):
    """组件测试显式准备读数；生产顺序另由 Gate 测试验证。"""
    reading = await test_input_supervisor.read_speed_limit()
    return await test_input_supervisor.evaluate(test_input_proposal, test_input_constraints,
        test_input_state, test_input_authority, speed_limit_reading=reading)


test_temp_evaluate.__test__ = False


def make_constraints() -> MissionConstraints:
    '''构造测试所需的系统安全限制。'''

    return MissionConstraints(
        max_altitude_m=50.0,
        max_horizontal_speed_mps=8.0,
        max_mission_radius_m=100.0,
        min_battery_percent=25.0,
        max_state_age_ms=1_000,
        geofence=NedGeofence(
            north_min_m=-100.0,
            north_max_m=100.0,
            east_min_m=-100.0,
            east_max_m=100.0,
        ),
        allowed_skills=(SkillName.TAKEOFF, SkillName.GOTO),
    )


def make_state(**changes: object) -> WorldState:
    '''构造地面待起飞的健康飞行器状态。'''

    state = WorldState(
        state_id='state-1',
        source_timestamp_us=1,
        received_at=_NOW,
        state_age_ms=0,
        position_ned_m=Vector3(x=0.0, y=0.0, z=0.0),
        home_position_ned_m=Vector3(x=0.0, y=0.0, z=0.0),
        home_position_wgs84=GlobalPosition(
            latitude_deg=0.0, longitude_deg=0.0, altitude_amsl_m=0.0
        ),
        battery_percent=80.0,
        armed=False,
        landed=True,
        position_valid=True,
        home_valid=True,
        link_healthy=True,
        health_flags={
            'battery_connected': True,
            'battery_valid': True,
            'battery_fault_free': True,
            'failure_detector_clear': True,
            'preflight_checks_pass': True,
        },
    )
    return state.model_copy(update=changes)


def make_proposal(**changes: object) -> AtomicActionProposal:
    '''构造地面起飞提案。'''

    proposal = AtomicActionProposal(
        proposal_id='proposal-1',
        skill_name='takeoff',
        arguments={'target_altitude_m': 10.0},
        based_on_state_id='state-1',
    )
    return proposal.model_copy(update=changes)


def test_healthy_proposal_gets_stable_approval() -> None:
    '''验证全部检查通过后得到稳定的批准决定。'''

    source = FakeSpeedSource()
    supervisor = SafetySupervisor(source, policy_version='m4-v1', clock=lambda: _NOW)
    async def run_twice() -> tuple[SafetyDecision, SafetyDecision]:
        '''在同一输入上重复仲裁。'''

        first = await test_temp_evaluate(supervisor,
            make_proposal(), make_constraints(), make_state(), ControlAuthority.AGENT_ALLOWED,
        )
        second = await test_temp_evaluate(supervisor,
            make_proposal(), make_constraints(), make_state(), ControlAuthority.AGENT_ALLOWED,
        )
        return first, second

    first, second = asyncio.run(run_twice())
    assert first == second
    assert first.decision is SafetyDecisionType.APPROVE
    assert first.reason_codes == (SafetyReasonCode.CHECKS_PASSED,)
    assert source.calls == [2.0, 2.0]


def test_execution_gate_allocates_identity_after_trace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    '''决策已落盘才分配执行 ID；命令绑定该决策并使用注册表超时。'''
    from unittest.mock import AsyncMock
    from uuid import UUID

    path = tmp_path / 'trace.jsonl'
    backend = MockFlightExecutionBackend(make_state())
    execute = AsyncMock(wraps=backend.execute)
    monkeypatch.setattr(backend, 'execute', execute)
    allocated = []

    def allocate() -> UUID:
        '''分配时核对批准决策已写入，且尚未派发。'''
        records = tuple(TraceReplay(path).iter_safety_decision_records())
        assert len(records) == 1
        assert records[0].decision.decision is SafetyDecisionType.APPROVE
        execute.assert_not_called()
        allocated.append(True)
        return UUID(int=1)

    monkeypatch.setattr('safety.workflows.execution_gate.uuid4', allocate)
    gate = SafetyExecutionGate(
        SafetySupervisor(FakeSpeedSource(), policy_version='m4-v1', clock=lambda: _NOW),
        backend, TraceRecorder(path), lambda: ControlAuthority.AGENT_ALLOWED,
    )
    decision, result = asyncio.run(gate.submit(make_proposal(), make_constraints()))
    command = execute.call_args.args[0]
    assert allocated == [True]
    assert result is not None
    assert result.status is SkillExecutionStatus.SUCCEEDED
    assert command.execution_id == result.execution_id == f'exec-{UUID(int=1).hex}'
    assert command.proposal_id == decision.proposal_id
    assert command.decision_id == decision.decision_id
    assert command.approved_state_id == decision.checked_state_id
    assert command.skill_name is SkillName.TAKEOFF
    assert isinstance(command.arguments, TakeoffArgs)
    assert command.arguments.target_altitude_m == 10.0
    assert command.timeout_s == 30.0
    recorded, = TraceReplay(path).iter_skill_result_records()
    assert recorded.command == command
    assert recorded.result == result


@pytest.mark.parametrize('trace_fails', [False, True])
def test_execution_gate_never_allocates_or_dispatches_without_recorded_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, trace_fails: bool,
) -> None:
    '''拒绝或批准后的 Trace 写入失败，都不能生成执行 ID 或派发。'''
    from unittest.mock import AsyncMock, Mock

    backend = MockFlightExecutionBackend(make_state())
    execute = AsyncMock(side_effect=AssertionError('must not dispatch'))
    allocate = Mock(side_effect=AssertionError('must not allocate'))
    monkeypatch.setattr(backend, 'execute', execute)
    monkeypatch.setattr('safety.workflows.execution_gate.uuid4', allocate)
    path = tmp_path / 'trace.jsonl'
    recorder = TraceRecorder(path)
    if trace_fails:
        monkeypatch.setattr(recorder, 'record_safety_decision', Mock(side_effect=OSError('trace unavailable')))
    gate = SafetyExecutionGate(
        SafetySupervisor(FakeSpeedSource(), policy_version='m4-v1', clock=lambda: _NOW),
        backend, recorder,
        lambda: ControlAuthority.AGENT_ALLOWED if trace_fails else ControlAuthority.HUMAN_CONTROL_ACTIVE,
    )
    if trace_fails:
        with pytest.raises(OSError, match='trace unavailable'):
            asyncio.run(gate.submit(make_proposal(), make_constraints()))
    else:
        decision, result = asyncio.run(gate.submit(make_proposal(), make_constraints()))
        assert decision.decision is SafetyDecisionType.REJECT
        assert result is None
        assert next(TraceReplay(path).iter_safety_decision_records()).decision == decision
    allocate.assert_not_called()
    execute.assert_not_called()
    if path.exists():
        assert not tuple(TraceReplay(path).iter_skill_result_records())
        assert not tuple(TraceReplay(path).iter_skill_execution_error_records())


@pytest.mark.parametrize('outcome', ['failed', 'timed_out', 'result_trace_failure', 'error', 'error_trace_failure'])
def test_execution_gate_records_outcomes_without_retrying(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture, outcome: str,
) -> None:
    '''结果落盘、单次执行及双重故障时保留原执行异常。'''
    from unittest.mock import AsyncMock, Mock

    path = tmp_path / 'trace.jsonl'
    recorder = TraceRecorder(path)
    backend = MockFlightExecutionBackend(make_state())
    original_execute = backend.execute
    original_error = OSError('backend execution unavailable')
    returned = []

    async def execute_result(command):
        assert len(tuple(TraceReplay(path).iter_safety_decision_records())) == 1
        if outcome in {'error', 'error_trace_failure'}:
            raise original_error
        result = await original_execute(command)
        if outcome in {'failed', 'timed_out'}:
            result = result.model_copy(update={
                'status': SkillExecutionStatus.FAILED if outcome == 'failed' else SkillExecutionStatus.TIMED_OUT,
                'failure_code': 'TEST_BACKEND_FAILURE',
            })
        returned.append(result)
        return result

    execute = AsyncMock(side_effect=execute_result)
    monkeypatch.setattr(backend, 'execute', execute)
    if outcome in {'result_trace_failure', 'error_trace_failure'}:
        method = 'record_skill_result' if outcome == 'result_trace_failure' else 'record_skill_execution_error'
        monkeypatch.setattr(recorder, method, Mock(side_effect=PermissionError('trace denied')))
    gate = SafetyExecutionGate(
        SafetySupervisor(FakeSpeedSource(), policy_version='m4-v1', clock=lambda: _NOW),
        backend, recorder, lambda: ControlAuthority.AGENT_ALLOWED,
    )
    if outcome in {'error', 'error_trace_failure'}:
        with pytest.raises(OSError) as captured:
            asyncio.run(gate.submit(make_proposal(), make_constraints()))
        assert captured.value is original_error
        if outcome == 'error_trace_failure':
            assert 'trace denied' in original_error.__notes__[0]
            assert 'SKILL_EXECUTION_ERROR_TRACE_WRITE_FAILED' in caplog.text
            assert not tuple(TraceReplay(path).iter_skill_execution_error_records())
        else:
            record, = TraceReplay(path).iter_skill_execution_error_records()
            assert record.command == execute.call_args.args[0]
            assert (record.error_type, record.error_message) == ('OSError', str(original_error))
        assert not tuple(TraceReplay(path).iter_skill_result_records())
    elif outcome == 'result_trace_failure':
        with pytest.raises(RuntimeError, match='SKILL_RESULT_TRACE_WRITE_FAILED.*do not retry') as captured:
            asyncio.run(gate.submit(make_proposal(), make_constraints()))
        assert isinstance(captured.value.__cause__, PermissionError)
        assert execute.call_args.args[0].execution_id in str(captured.value)
        assert len(returned) == 1  # Backend 已执行并返回，不得报告为零派发。
        assert not tuple(TraceReplay(path).iter_skill_result_records())
        assert not tuple(TraceReplay(path).iter_skill_execution_error_records())
    else:
        _, result = asyncio.run(gate.submit(make_proposal(), make_constraints()))
        record, = TraceReplay(path).iter_skill_result_records()
        assert record.command == execute.call_args.args[0]
        assert record.result == result == returned[0]
    execute.assert_awaited_once()


def test_execution_gate_uses_snapshot_during_async_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    '''参数读取期间调用方修改提案，不得改变已经检查的命令参数。'''
    from unittest.mock import AsyncMock

    proposal = make_proposal()

    class MutatingSpeedSource(FakeSpeedSource):
        async def read_validated_speed_limit(self, *, max_age_s: float) -> float:
            '''模拟异步读取期间外部修改原始提案。'''
            proposal.arguments['target_altitude_m'] = 20.0
            return await super().read_validated_speed_limit(max_age_s=max_age_s)

    backend = MockFlightExecutionBackend(make_state())
    execute = AsyncMock(wraps=backend.execute)
    monkeypatch.setattr(backend, 'execute', execute)
    gate = SafetyExecutionGate(
        SafetySupervisor(MutatingSpeedSource(), policy_version='m4-v1', clock=lambda: _NOW),
        backend, TraceRecorder(tmp_path / 'trace.jsonl'), lambda: ControlAuthority.AGENT_ALLOWED,
    )
    decision, result = asyncio.run(gate.submit(proposal, make_constraints()))
    assert decision.decision is SafetyDecisionType.APPROVE
    assert result is not None
    assert proposal.arguments['target_altitude_m'] == 20.0
    assert execute.call_args.args[0].arguments.target_altitude_m == 10.0


def test_temp_invalid_schema_and_stale_state_reject_after_evidence_preparation() -> None:
    '''验证证据准备后，无效参数及过期状态仍按顺序拒绝。'''

    source = FakeSpeedSource()
    decision = asyncio.run(
        test_temp_evaluate(SafetySupervisor(source, policy_version='m4-v1', clock=lambda: _NOW),
            make_proposal(arguments={'target_altitude_m': -1.0}),
            make_constraints(),
            make_state(received_at=_NOW - timedelta(seconds=3)),
            ControlAuthority.AGENT_ALLOWED,
        )
    )
    assert decision.decision is SafetyDecisionType.REJECT
    assert decision.reason_codes == (
        SafetyReasonCode.INVALID_SCHEMA,
        SafetyReasonCode.STALE_STATE,
    )
    assert source.calls == [2.0]


@pytest.mark.parametrize(
    ('value', 'error', 'reason'),
    [
        (12.0, None, SafetyReasonCode.SPEED_ABOVE_ENVELOPE),
        (0.0, None, SafetyReasonCode.SYSTEM_UNHEALTHY),
        (
            8.0,
            Px4ParameterReadError('PX4 unavailable'),
            SafetyReasonCode.SYSTEM_UNHEALTHY,
        ),
    ],
)
def test_unusable_px4_speed_evidence_rejects(
    value: float, error: Exception | None, reason: SafetyReasonCode
) -> None:
    '''验证限速超任务约束、值无效或读取失败均拒绝。'''

    source = FakeSpeedSource(value=value, error=error)
    decision = asyncio.run(
        test_temp_evaluate(SafetySupervisor(source, policy_version='m4-v1', clock=lambda: _NOW),
            make_proposal(), make_constraints(), make_state(), ControlAuthority.AGENT_ALLOWED,
        )
    )
    assert decision.decision is SafetyDecisionType.REJECT
    assert decision.reason_codes == (reason,)


@pytest.mark.parametrize('test_input_format', ['legacy', 'position', 'land'])
def test_state_becoming_stale_during_parameter_read_rejects(test_input_format: str) -> None:
    '''限速读取跨越旧格式、快速档或慢速档期限时均拒绝。'''
    test_temp_current = [_NOW]
    state = make_state()
    if test_input_format != 'legacy':
        state = state.model_copy(update={'freshness': WorldStateFreshness(
            snapshot_at=_NOW, local_position_received_at=_NOW,
            status_received_at=_NOW, battery_received_at=_NOW,
            land_detected_received_at=_NOW - timedelta(
                milliseconds=1490 if test_input_format == 'land' else 0),
        )})

    class TestTempAdvancingSource(FakeSpeedSource):
        '''模拟参数读取期间推进时钟，不替换生产复核。'''

        async def read_validated_speed_limit(self, *, max_age_s: float) -> float:
            '''返回前使选定报文过期，同时让新格式快照仍未超过缓存上限。'''
            test_temp_current[0] += timedelta(milliseconds=(
                2000 if test_input_format == 'legacy' else
                501 if test_input_format == 'position' else 20))
            return await super().read_validated_speed_limit(max_age_s=max_age_s)

    decision = asyncio.run(test_temp_evaluate(SafetySupervisor(TestTempAdvancingSource(),
        policy_version='m4-v1', clock=lambda: test_temp_current[0]),
            make_proposal(), make_constraints(), state, ControlAuthority.AGENT_ALLOWED))
    assert decision.reason_codes == (SafetyReasonCode.STALE_STATE,)


def test_px4_read_failure_keeps_original_diagnostic(caplog: pytest.LogCaptureFixture) -> None:
    '''验证已知飞控读取故障拒绝放行且日志保留原始原因。'''

    source = FakeSpeedSource(error=Px4ParameterReadError('heartbeat timed out'))
    decision = asyncio.run(
        test_temp_evaluate(SafetySupervisor(source, policy_version='m4-v1', clock=lambda: _NOW),
            make_proposal(), make_constraints(), make_state(), ControlAuthority.AGENT_ALLOWED,
        )
    )
    assert decision.reason_codes == (SafetyReasonCode.SYSTEM_UNHEALTHY,)
    assert 'heartbeat timed out' in caplog.text


def test_programming_error_is_not_disguised_as_px4_failure() -> None:
    '''验证非协议异常原样传播，避免掩盖代码缺陷。'''

    source = FakeSpeedSource(error=AttributeError('misspelled method'))
    with pytest.raises(AttributeError, match='misspelled method'):
        asyncio.run(
            test_temp_evaluate(SafetySupervisor(source, policy_version='m4-v1', clock=lambda: _NOW),
                make_proposal(), make_constraints(), make_state(), ControlAuthority.AGENT_ALLOWED,
            )
        )


def test_late_stale_state_precedes_speed_rejection() -> None:
    '''验证异步读取后出现多种错误时仍遵守检查顺序。'''

    current = [_NOW]

    class SlowSpeedSource(FakeSpeedSource):
        '''模拟超限参数在状态变旧后才返回。'''

        async def read_validated_speed_limit(self, *, max_age_s: float) -> float:
            '''推进时钟并返回超限速度。'''

            current[0] += timedelta(seconds=2)
            return await super().read_validated_speed_limit(max_age_s=max_age_s)

    decision = asyncio.run(
        test_temp_evaluate(SafetySupervisor(
            SlowSpeedSource(value=12.0), policy_version='m4-v1', clock=lambda: current[0]
        ),make_proposal(), make_constraints(), make_state(),
                   ControlAuthority.AGENT_ALLOWED)
    )
    assert decision.reason_codes == (
        SafetyReasonCode.STALE_STATE,
        SafetyReasonCode.SPEED_ABOVE_ENVELOPE,
    )


@pytest.mark.parametrize('test_input_reject', [None, 'battery', 'authority', 'position', 'bound_id'])
def test_temp_gate_waits_before_binding_and_checks_updated_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, test_input_reject: str | None,
) -> None:
    '''真实 Gate 等待参数后才取状态，身份、健康和权限检查不沿用旧结果。'''
    from unittest.mock import AsyncMock

    test_temp_now = [_NOW]
    test_temp_events = []
    test_input_arguments = {'target_altitude_m': 10.0}
    backend = MockFlightExecutionBackend(make_state())

    class TestTempDelayedSource:
        async def read_validated_speed_limit_reading(self, *, max_age_s):
            test_temp_events.append('speed')
            await asyncio.sleep(0)
            test_temp_now[0] += timedelta(milliseconds=600)
            test_input_arguments['target_altitude_m'] = 20.0
            backend._state = make_state(state_id='after-wait', received_at=test_temp_now[0],
                battery_percent=10.0 if test_input_reject == 'battery' else 80.0,
                freshness=WorldStateFreshness(snapshot_at=test_temp_now[0],
                    local_position_received_at=test_temp_now[0] - timedelta(
                        milliseconds=501 if test_input_reject == 'position' else 0),
                    status_received_at=test_temp_now[0], battery_received_at=test_temp_now[0],
                    land_detected_received_at=test_temp_now[0]))
            return SimpleNamespace(value=8., received_at=test_temp_now[0])

    test_temp_original_read = backend.get_world_state

    async def get_world_state():
        test_temp_events.append('state')
        return await test_temp_original_read()

    def test_temp_authority():
        test_temp_events.append('authority')
        return ControlAuthority.UNKNOWN if test_input_reject == 'authority' else ControlAuthority.AGENT_ALLOWED

    monkeypatch.setattr(backend, 'get_world_state', get_world_state)
    execute = AsyncMock(wraps=backend.execute)
    monkeypatch.setattr(backend, 'execute', execute)
    path = tmp_path / 'safety.jsonl'
    gate = SafetyExecutionGate(SafetySupervisor(TestTempDelayedSource(), policy_version='test-order',
        clock=lambda: test_temp_now[0]), backend, TraceRecorder(path), test_temp_authority)
    decision, result = asyncio.run(gate.submit(make_proposal(), make_constraints())
        if test_input_reject == 'bound_id' else gate.submit_action(
            SkillName.TAKEOFF, test_input_arguments, 'proposal-after-wait', make_constraints()))
    assert test_temp_events == ['speed', 'state', 'authority']
    record, = TraceReplay(path).iter_safety_decision_records()
    assert decision.checked_state_id == 'after-wait'
    assert record.proposal.based_on_state_id == ('state-1' if test_input_reject == 'bound_id' else 'after-wait')
    if test_input_reject is None:
        assert decision.decision is SafetyDecisionType.APPROVE and result is not None
        assert execute.call_args.args[0].approved_state_id == 'after-wait'
        assert execute.call_args.args[0].arguments.target_altitude_m == 10.0
    else:
        assert decision.decision is SafetyDecisionType.REJECT and result is None
        if test_input_reject == 'bound_id':
            assert SafetyReasonCode.STATE_ID_MISMATCH in decision.reason_codes
        execute.assert_not_called()


@pytest.mark.parametrize('test_input_time', [_NOW - timedelta(seconds=3),
                                          _NOW + timedelta(seconds=1), _NOW.replace(tzinfo=None)])
def test_temp_parameter_evidence_keeps_actual_receipt_time(test_input_time: datetime) -> None:
    '''即便来源已验证，等待结束后的真实时间戳仍须有效，不以准备时间顶替。'''
    supervisor = SafetySupervisor(FakeSpeedSource(), policy_version='test-order', clock=lambda: _NOW)
    decision = asyncio.run(supervisor.evaluate(make_proposal(), make_constraints(), make_state(),
        ControlAuthority.AGENT_ALLOWED,
        speed_limit_reading=SimpleNamespace(value=8., received_at=test_input_time)))
    assert decision.reason_codes == (SafetyReasonCode.SYSTEM_UNHEALTHY,)


def test_temp_final_state_check_still_rejects_after_local_delay() -> None:
    '''取消参数等待后，检查计算自身跨过位置期限仍不能放行。'''
    test_temp_times = iter([_NOW, _NOW, _NOW + timedelta(milliseconds=501)])
    state = make_state(freshness=WorldStateFreshness(snapshot_at=_NOW,
        local_position_received_at=_NOW, status_received_at=_NOW,
        battery_received_at=_NOW, land_detected_received_at=_NOW))
    supervisor = SafetySupervisor(FakeSpeedSource(), policy_version='test-order',
                                   clock=lambda: next(test_temp_times))
    decision = asyncio.run(supervisor.evaluate(make_proposal(), make_constraints(), state,
        ControlAuthority.AGENT_ALLOWED, speed_limit_reading=SimpleNamespace(value=8., received_at=_NOW)))
    assert decision.reason_codes == (SafetyReasonCode.STALE_STATE,)


def test_temp_state_wait_does_not_refresh_parameter_receipt(tmp_path: Path) -> None:
    '''状态读取本身若挂起，不能把旧参数证据重新计时后放行。'''
    test_temp_now = [_NOW]

    class TestTempSlowBackend(MockFlightExecutionBackend):
        async def get_world_state(self):
            await asyncio.sleep(0)
            test_temp_now[0] += timedelta(seconds=3)
            return make_state(received_at=test_temp_now[0])

    gate = SafetyExecutionGate(SafetySupervisor(FakeSpeedSource(), policy_version='test-order',
        clock=lambda: test_temp_now[0]), TestTempSlowBackend(make_state()),
        TraceRecorder(tmp_path / 'safety.jsonl'), lambda: ControlAuthority.AGENT_ALLOWED)
    decision, result = asyncio.run(gate.submit_action(SkillName.TAKEOFF,
        {'target_altitude_m': 10.}, 'proposal-1', make_constraints()))
    assert decision.reason_codes == (SafetyReasonCode.SYSTEM_UNHEALTHY,) and result is None
