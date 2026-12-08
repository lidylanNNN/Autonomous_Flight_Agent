'''从提交的 OSM 摘录独立核对真实校园目录，不以测试替身代替原始地点。'''
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from map.components.catalog import Catalog

ROOT = Path(__file__).resolve().parents[3]


def test_temp_purdue_matches_osm_excerpt() -> None:
    '''名称、版本和代表点必须来自真实摘录，不能夹带人员真值或仿真高度。'''
    path = ROOT / 'map/config/purdue_places.json'
    data = json.loads(path.read_text())
    source = ET.parse(path.with_suffix('.source.osm')).getroot()
    way = source.find('way')
    nodes = {node.get('id'): node for node in source.findall('node')}
    ring = [node.get('ref') for node in way.findall('nd')]
    assert ring[0] == ring[-1]
    ring = ring[:-1]
    expected_output_lat = sum(float(nodes[key].get('lat')) for key in ring) / len(ring)
    expected_output_lon = sum(float(nodes[key].get('lon')) for key in ring) / len(ring)
    expected_output_name = next(tag.get('v') for tag in way.findall('tag') if tag.get('k') == 'name')
    catalog = Catalog(path)
    result = catalog.resolve(json.dumps({'query': expected_output_name}))
    assert result['status'] == 'UNIQUE' and result['candidate_cnt'] == 1
    place = result['candidates'][0]
    assert place['place_id'] == 'osm:way:' + way.get('id')
    assert place['osm_version'] == int(way.get('version'))
    assert place['latitude_deg'] == pytest.approx(expected_output_lat, abs=1e-12)
    assert place['longitude_deg'] == pytest.approx(expected_output_lon, abs=1e-12)
    assert data['places'][0]['names'] == [expected_output_name]
    assert place['building_height_m'] is None and place['roof_geometry'] is None
    assert result['catalog_sha256'] == hashlib.sha256(path.read_bytes()).hexdigest()


def test_temp_purdue_is_selected_explicitly() -> None:
    '''新增校园目录不改变默认空目录，不把区域名或未知名称当作地点。'''
    catalog = Catalog(ROOT / 'map/config/purdue_places.json')
    for test_input_query in ['普渡大学', 'test_temp_unknown_building']:
        result = catalog.resolve(json.dumps({'query': test_input_query}))
        assert result['status'] == 'NOT_FOUND' and result['candidates'] == []
    assert Catalog(ROOT / 'map/config/places.json').place_cnt == 0


@pytest.mark.parametrize(('test_input_query', 'expected_output_status'), [
    ('University Hall', 'UNIQUE'), ('UNIV', 'UNIQUE'), ('Purdue University Hall', 'UNIQUE'),
    ('普渡大学的大学礼堂', 'AMBIGUOUS'), ('大学会堂', 'AMBIGUOUS'), ('Hall', 'AMBIGUOUS'),
    ('University Hal (UNIV)', 'AMBIGUOUS'), ('London University Hall', 'NOT_FOUND'),
])
def test_temp_common_names(test_input_query: str, expected_output_status: str) -> None:
    '''名称可简写；中文、部分或拼写近似词需确认，不把未知区域丢掉。'''
    catalog = Catalog(ROOT / 'map/config/purdue_places.json')
    result = catalog.resolve(json.dumps({'query': test_input_query}))
    assert result['status'] == expected_output_status
    if result['candidates']:
        assert result['candidates'][0]['place_id'] == 'osm:way:158307901'


def test_temp_select_candidate_and_area() -> None:
    '''用户确认后按候选 ID 查原对象；区域不符或 ID 不存在不会误定位。'''
    catalog = Catalog(ROOT / 'map/config/purdue_places.json')
    result = catalog.resolve('{"query":"大学礼堂"}')
    place_id = result['candidates'][0]['place_id']
    assert catalog.resolve(json.dumps({'place_id': place_id, 'area': '普渡大学'}))['status'] == 'UNIQUE'
    assert catalog.resolve(json.dumps({'place_id': place_id, 'area': 'London'}))['status'] == 'NOT_FOUND'
    assert catalog.resolve('{"place_id":"osm:node:999"}')['status'] == 'NOT_FOUND'
