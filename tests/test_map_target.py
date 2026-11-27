'''验证地图参考与确认边界，不把构造的飞控数据当作 SITL 证据。'''
from __future__ import annotations

import math
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/operator_ui'))
from map_target import REFERENCE, prepare_target, project, reference_key, validate_state


@pytest.fixture
def test_input_state() -> dict:
    '''构造有效的飞控参考快照，只替换外部消息来源。'''
    return {'local_received_at': time.time(), 'global_received_at': time.time(),
        'local': {'ref_lat': REFERENCE['latitude_deg'], 'ref_lon': REFERENCE['longitude_deg'],
            'ref_alt': 38.0, 'ref_timestamp': 100, 'xy_reset_counter': 0, 'z_reset_counter': 0,
            'xy_valid': True, 'z_valid': True, 'xy_global': True, 'z_global': True,
            'x': 0.0, 'y': 0.0, 'z': 0.0},
        'global': {'lat': REFERENCE['latitude_deg'], 'lon': REFERENCE['longitude_deg'],
                   'alt': 38.0, 'lat_lon_valid': True, 'alt_valid': True}}


def test_temp_north_and_east_not_swapped(test_input_state: dict) -> None:
    '''用已知子午线位移发现 ENU/NED 轴交换与经纬度反用。'''
    test_temp_local = test_input_state['local']
    test_input_latitude = test_temp_local['ref_lat'] + math.degrees(10 / 6371000)
    north, east = project(test_input_latitude, test_temp_local['ref_lon'],
                          test_temp_local['ref_lat'], test_temp_local['ref_lon'])
    assert north == pytest.approx(10, abs=1e-6)
    assert east == pytest.approx(0, abs=1e-6)


def test_temp_stale_or_wrong_world_rejected(test_input_state: dict) -> None:
    '''防止默认世界 GPS 或过期状态被用于 Baylands 确认。'''
    test_input_state['global']['lat'] = 47.4
    with pytest.raises(ValueError, match='不在 Baylands'):
        validate_state(test_input_state)
    test_input_state['global_received_at'] -= 10
    with pytest.raises(ValueError, match='过期'):
        validate_state(test_input_state)


def test_temp_reference_reset_invalidates_confirmation(test_input_state: dict) -> None:
    '''原点数值未变但重置计数变化时，旧确认也必须失效。'''
    target = prepare_target({'latitude': REFERENCE['latitude_deg'],
        'longitude': REFERENCE['longitude_deg'], 'altitude': 3, 'name': '观察点'}, test_input_state)
    assert target['reference_key'] == reference_key(test_input_state)
    test_input_state['local']['xy_reset_counter'] += 1
    assert target['reference_key'] != reference_key(test_input_state)


@pytest.mark.parametrize('test_input_value', [float('nan'), float('inf'), 91.0])
def test_temp_invalid_latitude_rejected(test_input_value: float, test_input_state: dict) -> None:
    '''拒绝无穷值、NaN 和越界纬度生成导航参数。'''
    with pytest.raises(ValueError):
        prepare_target({'latitude': test_input_value, 'longitude': -122,
                        'altitude': 3, 'name': '观察点'}, test_input_state)
