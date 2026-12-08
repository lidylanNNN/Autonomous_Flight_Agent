'''将地理目标转换为实际 PX4 局部坐标，不读取地图或模型内部推理。'''
from math import acos, cos, pi, radians, sin

from vehicle.contracts.skill_model import GoToArgs, GoToGeographicArgs
from vehicle.contracts.world_state_model import WorldState


class NavigationError(ValueError):
    '''参考原点缺失或投影超出当前局部导航用途，不能派发。'''


def project_target(target: GoToGeographicArgs, state: WorldState) -> GoToArgs:
    '''按冻结 PX4 MapProjection 投影到北/东米制目标，高度仍为局部正高度。'''
    reference = state.local_position_reference
    if reference is None or not state.position_valid:
        raise NavigationError('LOCAL_REFERENCE_UNAVAILABLE')
    latitude, longitude = radians(target.latitude_deg), radians(target.longitude_deg)
    ref_lat, ref_lon = radians(reference.latitude_deg), radians(reference.longitude_deg)
    cos_delta_lon = cos(longitude - ref_lon)
    arc = acos(max(-1.0, min(1.0, sin(ref_lat) * sin(latitude)
                            + cos(ref_lat) * cos(latitude) * cos_delta_lon)))
    # 对跖点没有唯一投影方向；正常目标的飞行范围仍由原 Gate 检查。
    if arc >= pi - 1e-6:
        raise NavigationError('PROJECTION_SINGULARITY')
    scale = arc / sin(arc) if arc else 1.0
    return GoToArgs(
        north_m=6371000 * scale * (cos(ref_lat) * sin(latitude) - sin(ref_lat) * cos(latitude) * cos_delta_lon),
        east_m=6371000 * scale * cos(latitude) * sin(longitude - ref_lon),
        altitude_m=target.altitude_m, acceptance_radius_m=target.acceptance_radius_m)
