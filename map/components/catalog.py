'''加载带来源与校验和的本地目录，返回地点候选或明确失败。'''
from __future__ import annotations

import hashlib
import json
import math
import re
import time
import unicodedata
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

ATTRIBUTION = '© OpenStreetMap contributors'
LICENSE_URL = 'https://opendatacommons.org/licenses/odbl/1-0/'
_FIELDS = {'place_id', 'name', 'osm_version', 'source_url', 'latitude_deg',
           'longitude_deg', 'position_basis', 'building_height_m', 'roof_geometry'}


class Catalog:
    '''启动时完整核对并持有目录快照，不在请求期间重新读盘。'''

    def __init__(self, path: Path) -> None:
        '''读取原始目录及旁侧校验和；无效目录抛出异常，不视为未找到。'''
        raw = path.read_bytes()
        self.sha256 = hashlib.sha256(raw).hexdigest()
        if path.with_suffix('.sha256').read_text().strip() != self.sha256:
            raise ValueError('CATALOG_HASH_MISMATCH')
        data = _object(json.loads(raw, object_pairs_hook=_unique_object))
        if (set(data) != {'schema_version', 'matching_version', 'area_names', 'bounds', 'sources', 'places'}
                or type(data['schema_version']) is not int or data['schema_version'] != 1
                or type(data['matching_version']) is not int or data['matching_version'] != 2
                or not isinstance(data['places'], list) or not isinstance(data['sources'], list)):
            raise ValueError('INVALID_CATALOG_SCHEMA')
        self._area_names = _names(data['area_names'])
        bounds = data['bounds']
        if bounds is not None:
            bounds = _object(bounds)
            if set(bounds) != {'south', 'north', 'west', 'east'}:
                raise ValueError('INVALID_CATALOG_BOUNDS')
            for key in bounds:
                _coordinate(bounds[key], 90 if key in {'south', 'north'} else 180)
            if bounds['south'] > bounds['north'] or bounds['west'] > bounds['east']:
                raise ValueError('INVALID_CATALOG_BOUNDS')
        for source in data['sources']:
            source = _object(source)
            if set(source) != {'source_url', 'fetched_at', 'sha256'}:
                raise ValueError('INVALID_CATALOG_SOURCE')
            if not isinstance(source['source_url'], str) or not source['source_url'].startswith('https://'):
                raise ValueError('INVALID_CATALOG_SOURCE')
            stamp = datetime.fromisoformat(source['fetched_at'])
            offset = stamp.utcoffset()
            if offset is None or offset.total_seconds() != 0:
                raise ValueError('INVALID_SOURCE_TIME')
            if not isinstance(source['sha256'], str) or not re.fullmatch('[0-9a-f]{64}', source['sha256']):
                raise ValueError('INVALID_SOURCE_HASH')
        self._places: list[dict[str, Any]] = []
        identifiers: set[str] = set()
        for place in data['places']:
            place = _object(place)
            if set(place) != _FIELDS | {'names', 'search_aliases', 'source_index'}:
                raise ValueError('INVALID_PLACE_FIELDS')
            match = re.fullmatch(r'osm:(node|way|relation):([1-9][0-9]*)', place['place_id'])
            if match is None or place['place_id'] in identifiers:
                raise ValueError('INVALID_PLACE_ID')
            identifiers.add(place['place_id'])
            if (type(place['osm_version']) is not int or place['osm_version'] <= 0
                    or place['source_url'] != f'https://www.openstreetmap.org/{match[1]}/{match[2]}'):
                raise ValueError('INVALID_OSM_REFERENCE')
            if (not isinstance(place['names'], list) or not place['names']
                    or any(not isinstance(name, str) or not normalize(name) for name in place['names'])
                    or not isinstance(place['name'], str) or place['name'] not in place['names']):
                raise ValueError('INVALID_PLACE_NAMES')
            _names(place['search_aliases'])
            if (type(place['source_index']) is not int
                    or not 0 <= place['source_index'] < len(data['sources'])):
                raise ValueError('MISSING_PLACE_SOURCE')
            _coordinate(place['latitude_deg'], 90)
            _coordinate(place['longitude_deg'], 180)
            if (bounds is None or not bounds['south'] <= place['latitude_deg'] <= bounds['north']
                    or not bounds['west'] <= place['longitude_deg'] <= bounds['east']):
                raise ValueError('PLACE_OUTSIDE_CATALOG_BOUNDS')
            if (place['position_basis'] not in {'osm_node', 'osm_geometry_representative_point'}
                    or place['building_height_m'] is not None or place['roof_geometry'] is not None):
                raise ValueError('UNSUPPORTED_BUILDING_DATA')
            self._places.append(place)
        self._places.sort(key=lambda place: place['place_id'])
        self.place_cnt = len(self._places)

    def resolve(self, text: str) -> dict[str, Any]:
        '''查询常用名称或确认后的 ID；近似命中只返回待确认候选。'''
        started = time.monotonic()
        query = place_id = area = None
        try:
            value = _object(json.loads(text, object_pairs_hook=_unique_object))
            if (set(value) - {'query', 'place_id', 'area'}
                    or len(set(value) & {'query', 'place_id'}) != 1):
                raise ValueError('INVALID_INPUT')
            for item in value.values():
                if not isinstance(item, str) or not 1 <= len(normalize(item)) <= 80:
                    raise ValueError('INVALID_INPUT')
            query, place_id, area = value.get('query'), value.get('place_id'), value.get('area')
        except (ValueError, TypeError):
            return self.result(None, 'ERROR', [], 'INVALID_INPUT')
        try:
            candidates = []
            strong = []
            variants = {normalize(query)} if query is not None else set()
            for region in self._area_names:
                normalized_area = normalize(region)
                for name in tuple(variants):
                    for prefix in ((normalized_area + ' ',) if normalized_area.isascii()
                                   else (normalized_area + '的', normalized_area)):
                        if name.startswith(prefix):
                            variants.add(name[len(prefix):].strip())
                    if name.endswith(' ' + normalized_area):
                        variants.add(name[:-len(normalized_area)].strip())
            variants.discard('')
            area_matches = area is None or normalize(area) in {normalize(a) for a in self._area_names}
            for place in self._places:
                if time.monotonic() - started >= 1.0:
                    return self.result(query, 'ERROR', [], 'QUERY_TIMEOUT', place_id, area)
                if not area_matches:
                    continue
                method, names = _match(place, variants, place_id)
                if names:
                    candidate = {key: place[key] for key in _FIELDS} | {
                        'matched_names': names, 'match_method': method}
                    (strong if method in {'name', 'short_name', 'place_id'} else candidates).append(candidate)
            if time.monotonic() - started >= 1.0:
                return self.result(query, 'ERROR', [], 'QUERY_TIMEOUT', place_id, area)
            status = 'UNIQUE' if len(strong) == 1 else 'AMBIGUOUS' if strong or candidates else 'NOT_FOUND'
            return self.result(query, status, strong or candidates, None, place_id, area)
        except Exception:  # noqa: BLE001 -- 查询异常保留故障语义
            return self.result(query, 'ERROR', [], 'SERVICE_ERROR', place_id, area)

    def result(self, query: str | None, status: str, candidates: list[dict[str, Any]],
               error_code: str | None = None, place_id: str | None = None,
               area: str | None = None) -> dict[str, Any]:
        '''生成统一业务输出；状态通过字段判断，不解析 message。'''
        return {'schema_version': 1, 'matching_version': 2, 'requested_place_id': place_id,
                'area': area, 'source': 'resolve_poi_server', 'query': query,
                'status': status, 'catalog_sha256': self.sha256, 'attribution': ATTRIBUTION,
                'license_url': LICENSE_URL, 'candidates': candidates, 'candidate_cnt': len(candidates),
                'error_code': error_code, 'message': error_code or {
                    'UNIQUE': '当前目录中找到唯一候选，不代表飞行批准。',
                    'AMBIGUOUS': '找到待确认候选，请根据名称和区域向用户确认。',
                    'NOT_FOUND': '当前本地目录中未找到该名称，不代表现实中不存在。',
                }.get(status, '查询未完成。')}


def normalize(text: str) -> str:
    '''统一字符、大小写和空白，保留原始名称供结果追溯。'''
    return ' '.join(unicodedata.normalize('NFKC', text).split()).casefold()


def _names(value: Any) -> list[str]:
    '''校验人工维护的区域和检索词；不接受空词或非文本。'''
    if not isinstance(value, list) or any(not isinstance(v, str) or not normalize(v) for v in value):
        raise ValueError('INVALID_SEARCH_NAMES')
    return value


def _match(place: dict[str, Any], variants: set[str], place_id: str | None) -> tuple[str, list[str]]:
    '''明确名称优先；部分、近似及项目检索词只能作为候选。'''
    if place_id is not None:
        return ('place_id', [place['name']]) if place['place_id'] == place_id else ('', [])
    for name in place['names']:
        normalized = normalize(name)
        if normalized in variants:
            return 'name', [name]
        shortened = re.fullmatch(r'(.+?)\s*\(([^()]+)\)', normalized)
        if shortened and variants & {shortened[1].strip(), shortened[2].strip()}:
            return 'short_name', [name]
    for name in place['search_aliases']:
        if normalize(name) in variants:
            return 'search_alias', [name]
    for name in place['names']:
        normalized = normalize(name)
        for query in sorted(variants):
            if len(query) >= 2 and query in normalized:
                return 'partial', [name]
            if (len(query) >= 4 and len(query.split()) == len(normalized.split())
                    and SequenceMatcher(None, query, normalized).ratio() >= .86):
                return 'similar', [name]
    return '', []


def _object(value: Any) -> dict[str, Any]:
    '''只接受 JSON 对象，避免把其他 JSON 类型当作空对象。'''
    if not isinstance(value, dict):
        raise TypeError('EXPECTED_OBJECT')
    return value


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    '''拒绝重复 JSON 字段，避免校验和使用时采用不同值。'''
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('DUPLICATE_FIELD')
        result[key] = value
    return result


def _coordinate(value: Any, limit: int) -> None:
    '''坐标必须是范围内的有限数值，布尔值不是坐标。'''
    if type(value) not in (int, float) or not math.isfinite(value) or not -limit <= value <= limit:
        raise ValueError('INVALID_COORDINATE')
