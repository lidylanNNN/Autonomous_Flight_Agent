'''加载带来源与校验和的本地目录，返回地点候选或明确失败。'''
from __future__ import annotations

import hashlib
import json
import math
import re
import time
import unicodedata
from datetime import datetime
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
        if (set(data) != {'schema_version', 'matching_version', 'bounds', 'sources', 'places'}
                or type(data['schema_version']) is not int or data['schema_version'] != 1
                or type(data['matching_version']) is not int or data['matching_version'] != 1
                or not isinstance(data['places'], list) or not isinstance(data['sources'], list)):
            raise ValueError('INVALID_CATALOG_SCHEMA')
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
            if set(place) != _FIELDS | {'names', 'source_index'}:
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
        '''仅按有效名称匹配；1 秒预算包含输入校验，截止时不返回成功。'''
        started = time.monotonic()
        query: str | None = None
        try:
            value = _object(json.loads(text, object_pairs_hook=_unique_object))
            if set(value) != {'query'} or not isinstance(value['query'], str):
                raise ValueError('INVALID_INPUT')
            normalized = normalize(value['query'])
            if not 1 <= len(normalized) <= 80:
                raise ValueError('INVALID_INPUT')
            query = value['query']
        except (ValueError, TypeError):
            return self.result(None, 'ERROR', [], 'INVALID_INPUT')
        try:
            candidates = []
            for place in self._places:
                if time.monotonic() - started >= 1.0:
                    return self.result(query, 'ERROR', [], 'QUERY_TIMEOUT')
                names = [name for name in place['names'] if normalize(name) == normalized]
                if names:
                    candidates.append({key: place[key] for key in _FIELDS} | {'matched_names': names})
            if time.monotonic() - started >= 1.0:
                return self.result(query, 'ERROR', [], 'QUERY_TIMEOUT')
            status = 'UNIQUE' if len(candidates) == 1 else 'AMBIGUOUS' if candidates else 'NOT_FOUND'
            return self.result(query, status, candidates)
        except Exception:  # noqa: BLE001 -- 查询异常须保留故障语义，不能返回未找到
            return self.result(query, 'ERROR', [], 'SERVICE_ERROR')

    def result(self, query: str | None, status: str, candidates: list[dict[str, Any]],
               error_code: str | None = None) -> dict[str, Any]:
        '''生成统一业务输出；状态通过字段判断，不解析 message。'''
        return {'schema_version': 1, 'source': 'resolve_poi_server', 'query': query,
                'status': status, 'catalog_sha256': self.sha256, 'attribution': ATTRIBUTION,
                'license_url': LICENSE_URL, 'candidates': candidates, 'candidate_cnt': len(candidates),
                'error_code': error_code, 'message': error_code or {
                    'UNIQUE': '当前目录中找到唯一候选，不代表飞行批准。',
                    'AMBIGUOUS': '当前目录中存在同名候选，需要进一步确认。',
                    'NOT_FOUND': '当前本地目录中未找到该名称，不代表现实中不存在。',
                }.get(status, '查询未完成。')}


def normalize(text: str) -> str:
    '''按已评审规则归一化名称，不进行模糊匹配或翻译。'''
    return ' '.join(unicodedata.normalize('NFKC', text).split()).casefold()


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
