'''Deterministic Skill Proposal schema checks.'''

from pydantic import ValidationError

from safety.contracts.constraints import MissionConstraints
from safety.contracts.proposal_model import AtomicActionProposal
from safety.contracts.safety_model import SafetyReasonCode
from vehicle.contracts.skill_model import SkillName, parse_skill_arguments


def check_proposal_schema(
    proposal: AtomicActionProposal,
    constraints: MissionConstraints,
) -> tuple[SafetyReasonCode, ...]:
    '''检查Skill授权范围和参数结构。'''

    try:
        skill_name = SkillName(proposal.skill_name)
    except ValueError:
        return (SafetyReasonCode.SKILL_NOT_ALLOWED,)

    invalid_schema = False
    try:
        parse_skill_arguments(skill_name, proposal.arguments)
    except ValidationError:
        invalid_schema = True

    reasons: list[SafetyReasonCode] = []
    if invalid_schema:
        reasons.append(SafetyReasonCode.INVALID_SCHEMA)
    if skill_name not in constraints.allowed_skills:
        reasons.append(SafetyReasonCode.SKILL_NOT_ALLOWED)
    return tuple(reasons)
