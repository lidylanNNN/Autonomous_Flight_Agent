'''验证真实失败目标的投影、输入限制和原点采集，不运行模型或飞机。'''
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from vehicle.components.navigation import NavigationError, project_target
from vehicle.components.world_state_aggregator import WorldStateAggregator
from vehicle.contracts.skill_model import GoToGeographicArgs
from vehicle.contracts.world_state_model import LocalPositionReference, WorldState


@pytest.fixture
def test_input_state() -> WorldState:
    '''使用真实失败试跑记录中的 PX4 参考，不把 Home 假设为局部原点。'''
    return WorldState(state_id='test_temp_state', source_timestamp_us=1,
        received_at=datetime.now(UTC), state_age_ms=0, position_valid=True,
        local_position_reference=LocalPositionReference(latitude_deg=40.42558937188871,
            longitude_deg=-86.9142431509456, altitude_amsl_m=.208012, reference_timestamp_us=9524000,
            xy_reset_counter=0))


def test_temp_real_failed_target_is_meters(test_input_state: WorldState) -> None:
    '''真实地图目标必须得到约 88 米的位移，发现遗漏地球半径、轴交换或以 Home 替代原点。'''
    target = GoToGeographicArgs(latitude_deg=40.425270258333335,
        longitude_deg=-86.91519288333332, altitude_m=30, acceptance_radius_m=1)
    local = project_target(target, test_input_state)
    assert local.north_m == pytest.approx(-35.48337631924458, abs=1e-6)
    assert local.east_m == pytest.approx(-80.39237981399589, abs=1e-6)
    assert local.altitude_m == 30 and local.acceptance_radius_m == 1
    reference = test_input_state.local_position_reference
    origin = target.model_copy(update={'latitude_deg': reference.latitude_deg, 'longitude_deg': reference.longitude_deg})
    assert abs(project_target(origin, test_input_state).north_m) < 1e-8
    assert abs(project_target(origin, test_input_state).east_m) < 1e-8
    with pytest.raises(NavigationError, match='LOCAL_REFERENCE_UNAVAILABLE'):
        project_target(target, test_input_state.model_copy(update={'local_position_reference': None}))


@pytest.mark.parametrize('test_input_changes', [
    {'latitude_deg': True}, {'longitude_deg': '8'}, {'latitude_deg': 91},
    {'longitude_deg': float('nan')}, {'altitude_m': 0}, {'acceptance_radius_m': -1},
    {'north_m': 1}, {'reference_timestamp_us': 1},
])
def test_temp_invalid_geographic_arguments(test_input_changes: dict) -> None:
    '''经纬度和业务单位严格校验，模型不能指定参考原点或局部航点。'''
    with pytest.raises(ValueError):
        GoToGeographicArgs.model_validate({'latitude_deg': 40, 'longitude_deg': -86,
            'altitude_m': 30, 'acceptance_radius_m': 1} | test_input_changes)


def test_temp_reference_updates_and_clears() -> None:
    '''PX4 每帧提供原点和重置版本；参考失效不能继续沿用旧值。'''
    aggregator = WorldStateAggregator()
    test_input_message = SimpleNamespace(timestamp=10, x=0., y=0., z=0., vx=0., vy=0., vz=0.,
        xy_valid=True, z_valid=True, xy_global=True, z_global=True, ref_lat=40., ref_lon=-86.,
        ref_alt=0., ref_timestamp=1, xy_reset_counter=0)
    aggregator.update_local_position(test_input_message)
    assert aggregator.snapshot().local_position_reference.latitude_deg == 40
    test_input_message.ref_lat=41;test_input_message.ref_timestamp=2;test_input_message.xy_reset_counter=1
    aggregator.update_local_position(test_input_message)
    reference=aggregator.snapshot().local_position_reference
    assert reference.latitude_deg==41 and reference.reference_timestamp_us==2 and reference.xy_reset_counter==1
    test_input_message.xy_global=False
    aggregator.update_local_position(test_input_message)
    assert aggregator.snapshot().local_position_reference is None
    test_input_message.xy_global=True;test_input_message.ref_lat=float('nan')
    aggregator.update_local_position(test_input_message)
    assert aggregator.snapshot().local_position_reference is None
