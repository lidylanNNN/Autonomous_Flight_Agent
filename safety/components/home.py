'''Deterministic global Home reference checks.'''

from safety.contracts.constraints import MissionConstraints
from safety.contracts.safety_model import SafetyReasonCode
from vehicle.contracts.skill_model import SkillName
from vehicle.contracts.world_state_model import WorldState


def check_home_reference(
    skill_name: SkillName,
    state: WorldState,
    constraints: MissionConstraints,
) -> tuple[SafetyReasonCode, ...]:
    '''RTL总要求全局Home，其他Skill遵守任务约束。'''

    if skill_name is not SkillName.RTL and not constraints.requires_home_position:
        return ()
    if not state.home_valid or state.home_position_wgs84 is None:
        return (SafetyReasonCode.HOME_REFERENCE_UNAVAILABLE,)
    return ()
