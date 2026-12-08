'''验证独立地图模块；所有地点均为测试数据，不是核实过的建筑。'''
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from map.components.catalog import Catalog


@pytest.fixture
def test_input_data() -> dict[str, Any]:
    '''构造带显式测试来源的目录，不作为真实 OSM 对象证据。'''
    return {'schema_version': 1, 'matching_version': 2, 'area_names': ['test_temp_area'],
            'bounds': {'south': 37, 'north': 38, 'west': -123, 'east': -121},
            'sources': [{'source_url': 'https://example.invalid/test_temp_places.osm',
                         'fetched_at': '2026-12-02T00:00:00Z', 'sha256': '0' * 64}],
            'places': [{'place_id': 'osm:node:1', 'name': 'test_temp_building',
                        'names': ['test_temp_building', '测试楼'], 'search_aliases': ['试验楼'], 'osm_version': 1,
                        'source_url': 'https://www.openstreetmap.org/node/1',
                        'latitude_deg': 37.4, 'longitude_deg': -122.0,
                        'position_basis': 'osm_node', 'building_height_m': None,
                        'roof_geometry': None, 'source_index': 0}]}


def test_temp_write_catalog(test_temp_dir: Path, test_input_data: dict) -> Path:
    '''为测试输入写入独立目录及原始字节校验和。'''
    test_temp_path = test_temp_dir / 'test_temp_places.json'
    test_temp_raw = json.dumps(test_input_data, ensure_ascii=False).encode()
    test_temp_path.write_bytes(test_temp_raw)
    test_temp_path.with_suffix('.sha256').write_text(hashlib.sha256(test_temp_raw).hexdigest())
    return test_temp_path


test_temp_write_catalog.__test__ = False


@pytest.mark.parametrize(('test_input_place_cnt', 'expected_output_status'), [
    (0, 'NOT_FOUND'), (1, 'UNIQUE'), (2, 'AMBIGUOUS'),
])
def test_temp_exact_lookup(tmp_path: Path, test_input_data: dict,
                           test_input_place_cnt: int, expected_output_status: str) -> None:
    '''同名不同 ID 保留全部候选，空目录不产生伪造坐标。'''
    if test_input_place_cnt == 2:
        test_input_data['places'].append(test_input_data['places'][0] | {
            'place_id': 'osm:way:1', 'source_url': 'https://www.openstreetmap.org/way/1',
            'position_basis': 'osm_geometry_representative_point'})
    if test_input_place_cnt == 0:
        test_input_data.update(places=[], bounds=None, sources=[])
    catalog = Catalog(test_temp_write_catalog(tmp_path, test_input_data))
    result = catalog.resolve('{"query":"  TEST_TEMP_BUILDING  "}')
    assert result['status'] == expected_output_status
    assert result['candidate_cnt'] == test_input_place_cnt
    assert result['error_code'] is None
    assert all(place['building_height_m'] is None for place in result['candidates'])
    assert catalog.resolve('{"query":"test_temp"}')['status'] == ('AMBIGUOUS' if test_input_place_cnt else 'NOT_FOUND')
    if test_input_place_cnt:
        assert catalog.resolve('{"query":"测试楼"}')['candidate_cnt'] == test_input_place_cnt
        assert catalog.resolve('{"query":"ＴＥＳＴ＿ＴＥＭＰ＿ＢＵＩＬＤＩＮＧ"}')['status'] == expected_output_status


@pytest.mark.parametrize('test_input_request', [
    '[]', '{}', 'null', '{"query":true}', '{"query":" "}',
    '{"query":"测试楼","latitude_deg":37.4}', '{"query":"测试楼","query":"另一栋"}',
    json.dumps({'query': 'x' * 81}), '{"query":"测试楼","place_id":"osm:node:1"}',
    '{"place_id":null}', '{"query":"测试楼","area":false}',
])
def test_temp_invalid_input(tmp_path: Path, test_input_data: dict, test_input_request: str) -> None:
    '''拒绝缺失字段、非文本名称、超长输入、未知字段和重复字段。'''
    catalog = Catalog(test_temp_write_catalog(tmp_path, test_input_data))
    result = catalog.resolve(test_input_request)
    assert result['status'] == 'ERROR' and result['error_code'] == 'INVALID_INPUT'
    assert result['candidates'] == [] and result['query'] is None


@pytest.mark.parametrize('test_input_fault', [
    'hash', 'duplicate', 'source', 'coordinate', 'height', 'bounds', 'version', 'schema',
])
def test_temp_bad_catalog(tmp_path: Path, test_input_data: dict, test_input_fault: str) -> None:
    '''坏数据不能加载，避免把数据故障伪装成未找到。'''
    if test_input_fault == 'duplicate':
        test_input_data['places'] *= 2
    elif test_input_fault == 'source':
        test_input_data['sources'] = []
    elif test_input_fault == 'coordinate':
        test_input_data['places'][0]['latitude_deg'] = float('nan')
    elif test_input_fault == 'height':
        test_input_data['places'][0]['building_height_m'] = 10
    elif test_input_fault == 'bounds':
        test_input_data['bounds'] = None
    elif test_input_fault == 'version':
        test_input_data['schema_version'] = True
    elif test_input_fault == 'schema':
        test_input_data['places'][0]['unknown'] = 1
    test_temp_path = test_temp_write_catalog(tmp_path, test_input_data)
    if test_input_fault == 'hash':
        test_temp_path.write_text('{}')
    with pytest.raises((ValueError, TypeError)):
        Catalog(test_temp_path)


def test_temp_timeout_and_internal_error(tmp_path: Path, test_input_data: dict,
                                         monkeypatch: pytest.MonkeyPatch) -> None:
    '''到期拒绝成功，查询内部异常保持故障语义并丢弃部分候选。'''
    catalog = Catalog(test_temp_write_catalog(tmp_path, test_input_data))
    test_temp_times = iter([0.0, 0.5, 1.0])
    monkeypatch.setattr('map.components.catalog.time.monotonic', lambda: next(test_temp_times))
    result = catalog.resolve('{"query":"测试楼"}')
    assert result['error_code'] == 'QUERY_TIMEOUT' and result['candidates'] == []
    monkeypatch.setattr('map.components.catalog.time.monotonic', lambda: 0.0)
    catalog._places[0]['names'] = [None]
    assert catalog.resolve('{"query":"测试楼"}')['error_code'] == 'SERVICE_ERROR'
