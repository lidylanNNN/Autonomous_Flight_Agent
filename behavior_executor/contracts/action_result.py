'''有限序列使用的普通 Python 结果，不依赖 ROS 类型。'''
from dataclasses import dataclass


@dataclass(frozen=True)
class ActionResult:
    '''一次原子动作的原始结果。'''

    success: bool
    output: str


@dataclass(frozen=True)
class BehaviorResult:
    '''与既有 ExecuteBehavior 字段一一对应。'''

    success: bool
    message: str
    info: int


class ActionUnavailable(RuntimeError):
    '''服务发现失败，动作未派发。'''


class ActionCallFailed(RuntimeError):
    '''调用异常，物理执行状态可能未知。'''
