'''确定性 JSON Lines Trace 回放器。'''

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError, model_validator

from safety.contracts.proposal_model import AtomicActionProposal
from safety.contracts.safety_model import SafetyDecision
from vehicle.contracts.skill_model import ApprovedSkillCommand, SkillResult
from vehicle.contracts.world_state_model import WorldState


class WorldStateTraceRecord(BaseModel):
    '''Trace 文件中的一个强类型 WorldState 记录。'''

    model_config = ConfigDict(extra='forbid', frozen=True)

    recorded_at: AwareDatetime
    type: Literal['world_state']
    state: WorldState


class SafetyDecisionTraceRecord(BaseModel):
    '''A proposal and its safety decision in the shared trace stream.'''

    model_config = ConfigDict(extra='forbid', frozen=True)

    recorded_at: AwareDatetime
    type: Literal['safety_decision']
    proposal: AtomicActionProposal
    decision: SafetyDecision


class TraceReplayError(ValueError):
    '''表示 Trace 内容无法可靠回放。'''


class ContentTraceRecord(BaseModel):
    '''保留原始文本，不去除空白或接受额外字段。'''

    model_config = ConfigDict(extra='forbid', frozen=True, strict=True)
    recorded_at: AwareDatetime


class ObservationTraceRecord(ContentTraceRecord):
    '''观察服务的完整响应。'''

    type: Literal['observation'] = 'observation'
    success: bool
    observation: str
    source: str
    message: str


class LLMResponseTraceRecord(ContentTraceRecord):
    '''实际 prompt 和 LLM 服务的完整响应。'''

    type: Literal['llm_response'] = 'llm_response'
    prompt: str
    success: bool
    response: str
    info: str


class AgentControlTraceRecord(ContentTraceRecord):
    '''主循环的目标和整轮用户确认记录，不代表安全批准。'''

    type: Literal['agent_control'] = 'agent_control'
    event: dict[str, object]


class SkillResultTraceRecord(ContentTraceRecord):
    '''批准命令与 Backend 返回的原始结果。'''

    type: Literal['skill_result'] = 'skill_result'
    command: ApprovedSkillCommand
    result: SkillResult

    @model_validator(mode='after')
    def check_identity(self) -> SkillResultTraceRecord:
        '''结果必须属于同一次执行、提案及动作。'''

        for field in ('execution_id', 'proposal_id', 'skill_name'):
            if getattr(self.command, field) != getattr(self.result, field):
                raise ValueError(f'skill result {field} does not match command')
        return self


class SkillExecutionErrorTraceRecord(ContentTraceRecord):
    '''Backend 调用异常，不表示已取得动作终态。'''

    type: Literal['skill_execution_error'] = 'skill_execution_error'
    command: ApprovedSkillCommand
    error_type: str
    error_message: str


type TraceRecord = (
    WorldStateTraceRecord | SafetyDecisionTraceRecord | ObservationTraceRecord
    | LLMResponseTraceRecord | SkillResultTraceRecord | SkillExecutionErrorTraceRecord
    | AgentControlTraceRecord
)


class TraceReplay:
    '''读取并定位 Trace 中的 WorldState 快照。'''

    def __init__(self, path: Path) -> None:
        '''绑定待回放的 JSON Lines 文件。'''

        self._path = path

    def iter_world_state_records(self) -> Iterator[WorldStateTraceRecord]:
        '''按记录顺序读取并校验 WorldState Trace。'''

        for record in self._iter_records():
            if isinstance(record, WorldStateTraceRecord):
                yield record

    def iter_safety_decision_records(self) -> Iterator[SafetyDecisionTraceRecord]:
        '''Read all validated safety decisions from the shared trace stream.'''

        for record in self._iter_records():
            if isinstance(record, SafetyDecisionTraceRecord):
                yield record

    def _iter_records(
        self,
    ) -> Iterator[TraceRecord]:
        previous_recorded_at: datetime | None = None
        with self._path.open(encoding='utf-8') as stream:
            for line_number, line in enumerate(stream, start=1):
                if not line.strip():
                    continue
                record = self._parse_record(line, line_number)
                if (
                    previous_recorded_at is not None
                    and record.recorded_at < previous_recorded_at
                ):
                    raise self._error(line_number, 'recorded_at is earlier than the prior record')
                previous_recorded_at = record.recorded_at
                yield record

    def iter_observation_records(self) -> Iterator[ObservationTraceRecord]:
        '''读取并校验完整观察响应。'''
        for record in self._iter_records():
            if isinstance(record, ObservationTraceRecord):
                yield record

    def iter_llm_response_records(self) -> Iterator[LLMResponseTraceRecord]:
        '''读取并校验 prompt 与完整模型响应。'''
        for record in self._iter_records():
            if isinstance(record, LLMResponseTraceRecord):
                yield record

    def iter_skill_result_records(self) -> Iterator[SkillResultTraceRecord]:
        '''读取并校验动作结果及其命令身份。'''
        for record in self._iter_records():
            if isinstance(record, SkillResultTraceRecord):
                yield record

    def iter_skill_execution_error_records(self) -> Iterator[SkillExecutionErrorTraceRecord]:
        '''读取并校验动作调用异常。'''
        for record in self._iter_records():
            if isinstance(record, SkillExecutionErrorTraceRecord):
                yield record

    def replay_world_states(self) -> tuple[WorldState, ...]:
        '''恢复文件中的全部 WorldState，保留原始记录顺序。'''

        return tuple(record.state for record in self.iter_world_state_records())

    def world_state_by_record(self, record_number: int) -> WorldState:
        '''按从 1 开始的记录序号返回 WorldState。'''

        if record_number < 1:
            raise ValueError('record_number must be at least 1')
        for current_number, record in enumerate(self.iter_world_state_records(), start=1):
            if current_number == record_number:
                return record.state
        raise IndexError(f'world state record {record_number} does not exist')

    def find_world_state(self, state_id: str) -> WorldState | None:
        '''按 state_id 查找第一个匹配的 WorldState。'''

        for record in self.iter_world_state_records():
            if record.state.state_id == state_id:
                return record.state
        return None

    def world_state_at_or_before(self, recorded_at: datetime) -> WorldState | None:
        '''返回指定记录时间点之前最近的 WorldState。'''

        if recorded_at.tzinfo is None:
            raise ValueError('recorded_at must include a timezone')
        latest: WorldState | None = None
        for record in self.iter_world_state_records():
            if record.recorded_at > recorded_at:
                break
            latest = record.state
        return latest

    def latest_world_state(self) -> WorldState | None:
        '''返回 Trace 中最后一个 WorldState；空文件返回 None。'''

        latest: WorldState | None = None
        for record in self.iter_world_state_records():
            latest = record.state
        return latest

    def _parse_record(
        self, line: str, line_number: int
    ) -> TraceRecord:
        '''解析单行 JSON，并将格式错误转换为可定位异常。'''

        try:
            payload = json.loads(line)
        except json.JSONDecodeError as error:
            raise self._error(line_number, f'invalid JSON: {error.msg}') from error
        is_safety = isinstance(payload, dict) and payload.get('type') == 'safety_decision'
        try:
            new_models: dict[str, type[TraceRecord]] = {
                'observation': ObservationTraceRecord,
                'agent_control': AgentControlTraceRecord,
                'llm_response': LLMResponseTraceRecord,
                'skill_result': SkillResultTraceRecord,
                'skill_execution_error': SkillExecutionErrorTraceRecord,
            }
            raw_kind = payload.get('type') if isinstance(payload, dict) else None
            kind = raw_kind if isinstance(raw_kind, str) else None
            if kind is not None and kind in new_models:
                return new_models[kind].model_validate_json(line)
            if is_safety:
                record = SafetyDecisionTraceRecord.model_validate(payload)
                if record.proposal.proposal_id != record.decision.proposal_id:
                    raise ValueError('safety decision does not belong to proposal')
                return record
            return WorldStateTraceRecord.model_validate(payload)
        except (ValidationError, ValueError) as error:
            kind = kind if kind in new_models else ('safety decision' if is_safety else 'world state')
            raise self._error(line_number, f'invalid {kind} record: {error}') from error

    def _error(self, line_number: int, message: str) -> TraceReplayError:
        '''构造包含文件和行号的回放错误。'''

        return TraceReplayError(f'{self._path}:{line_number}: {message}')
