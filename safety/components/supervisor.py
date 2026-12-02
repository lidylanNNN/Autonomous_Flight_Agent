'''确定性任务提案仲裁，不负责执行命令。'''

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256

from safety.components.authority import check_control_authority
from safety.components.battery import check_battery
from safety.components.envelope import (
    check_controller_speed_limit,
    check_flight_envelope,
    check_mission_radius,
)
from safety.components.geofence import check_geofence
from safety.components.health import check_system_health
from safety.components.home import check_home_reference
from safety.components.schema import check_proposal_schema
from safety.components.sequence import check_command_sequence
from safety.components.state import check_proposal_state
from safety.components.vehicle_state import check_vehicle_state
from safety.contracts.constraints import MissionConstraints
from safety.contracts.proposal_model import AtomicActionProposal
from safety.contracts.safety_model import (
    ControlAuthority,
    SafetyDecision,
    SafetyDecisionType,
    SafetyReasonCode,
)
from vehicle.contracts.controller_speed_limit_protocol import (
    ControllerSpeedLimitProtocol,
    ControllerSpeedLimitReading,
)
from vehicle.contracts.px4_parameter_error import Px4ParameterReadError
from vehicle.contracts.skill_model import SkillName, parse_skill_arguments
from vehicle.contracts.world_state_model import WorldState

_PARAMETER_MAX_AGE_S = 2.0
_LOGGER = logging.getLogger(__name__)


class SafetySupervisor:
    '''组合任务安全检查，读取当前PX4限速并返回唯一仲裁结果。'''

    def __init__(
        self,
        speed_limit_source: ControllerSpeedLimitProtocol,
        *,
        policy_version: str,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        '''固定限速来源、策略版本及可注入的时钟。'''

        if not policy_version:
            raise ValueError('policy_version must not be empty')
        self._speed_limit_source = speed_limit_source
        self._policy_version = policy_version
        self._clock = clock or (lambda: datetime.now(UTC))

    async def read_speed_limit(self) -> ControllerSpeedLimitReading | None:
        '''在获取检查状态前完成飞控参数等待；已知故障保留诊断并拒绝证据。'''
        try:
            return await self._speed_limit_source.read_validated_speed_limit_reading(
                max_age_s=_PARAMETER_MAX_AGE_S)
        except Px4ParameterReadError as error:
            _LOGGER.warning('PX4 speed limit evidence unavailable: %s', error, exc_info=True)
            return None

    async def evaluate(
        self,
        proposal: AtomicActionProposal,
        constraints: MissionConstraints,
        state: WorldState,
        authority: ControlAuthority,
        *,
        speed_limit_reading: ControllerSpeedLimitReading | None,
    ) -> SafetyDecision:
        '''只做完整同步检查，不再等待外部证据；异步签名保持调用形式一致。'''

        schema_reasons = check_proposal_schema(proposal, constraints)
        reasons: list[SafetyReasonCode] = list(schema_reasons)
        reasons.extend(check_proposal_state(proposal, constraints, state, now=self._clock()))
        reasons.extend(check_control_authority(authority))

        skill_name: SkillName | None = None
        if not schema_reasons:
            skill_name = SkillName(proposal.skill_name)
            arguments = parse_skill_arguments(skill_name, proposal.arguments)
            reasons.extend(check_vehicle_state(skill_name, state))
            reasons.extend(check_command_sequence(skill_name, state))
            reasons.extend(check_geofence(skill_name, arguments, state, constraints.geofence))
            reasons.extend(check_flight_envelope(skill_name, arguments, constraints))
            reasons.extend(check_mission_radius(skill_name, arguments, state, constraints))
            reasons.extend(check_battery(state, constraints))
            reasons.extend(check_system_health(skill_name, state))
            reasons.extend(check_home_reference(skill_name, state, constraints))

            if speed_limit_reading is None:
                reasons.append(SafetyReasonCode.SYSTEM_UNHEALTHY)
            else:
                reasons.extend(check_controller_speed_limit(speed_limit_reading.value, constraints))
                received_at = speed_limit_reading.received_at
                if received_at.tzinfo is None or not 0 <= (
                    self._clock() - received_at).total_seconds() <= _PARAMETER_MAX_AGE_S:
                    reasons.append(SafetyReasonCode.SYSTEM_UNHEALTHY)
            late_state_reasons = check_proposal_state(
                proposal, constraints, state, now=self._clock()
            )
            reasons[:0] = late_state_reasons
        ordered_reasons = tuple(dict.fromkeys(reasons))
        if ordered_reasons:
            decision_type = SafetyDecisionType.REJECT
        else:
            decision_type = SafetyDecisionType.APPROVE
            ordered_reasons = (SafetyReasonCode.CHECKS_PASSED,)

        identity = json.dumps(
            {
                'proposal': proposal.model_dump(mode='json'),
                'constraints': constraints.model_dump(mode='json'),
                'state': state.model_dump(mode='json'),
                'authority': authority.value,
                'decision': decision_type.value,
                'reasons': [reason.value for reason in ordered_reasons],
                'policy_version': self._policy_version,
            },
            sort_keys=True,
            separators=(',', ':'),
            allow_nan=False,
        )
        return SafetyDecision(
            decision_id=sha256(identity.encode('utf-8')).hexdigest(),
            proposal_id=proposal.proposal_id,
            decision=decision_type,
            reason_codes=ordered_reasons,
            checked_state_id=state.state_id,
            policy_version=self._policy_version,
        )
