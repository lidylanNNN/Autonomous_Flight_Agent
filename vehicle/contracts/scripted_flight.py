'''独立 M3 调试参数，不是 Agent 任务协议。'''
from dataclasses import dataclass


@dataclass(frozen=True)
class ScriptedFlightParameters:
    '''M3 固定飞行脚本的可调参数。'''

    takeoff_altitude_m: float = 10.0
    goto_north_m: float = 10.0
    goto_east_m: float = 5.0
    goto_altitude_m: float = 10.0
    acceptance_radius_m: float = 1.0
    hold_duration_s: float = 3.0
    skill_timeout_s: float = 60.0
