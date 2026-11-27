'''按 PX4 的球面等距方位投影，将已确认 WGS84 标记转换为 goto 参数。'''
from __future__ import annotations

import json
import math
import time
from pathlib import Path

EARTH_RADIUS_M = 6371000.0
REFERENCE = json.loads((Path(__file__).resolve().parents[2] /
    'configs/baylands/resources.json').read_text())['reference']


def reference_key(state: dict) -> tuple:
    '''确认绑定局部原点和重置计数，拒绝旧参考下的目标。'''
    local = state['local']
    return tuple(local[key] for key in ('ref_timestamp', 'ref_lat', 'ref_lon',
        'ref_alt', 'xy_reset_counter', 'z_reset_counter'))


def validate_state(state: dict) -> None:
    '''位置须新鲜、有效且具有全局参考，并位于 Baylands 附近。'''
    for key in ('local_received_at', 'global_received_at'):
        if not 0 <= time.time() - state.get(key, 0) <= 2:
            raise ValueError('地图位置未就绪或已过期')
    local = state['local']
    if not all(local[key] for key in ('xy_valid', 'z_valid', 'xy_global', 'z_global')):
        raise ValueError('PX4 局部参考无效')
    if not local['ref_timestamp'] or not all(isinstance(local[key], (int, float)) and math.isfinite(local[key]) for key in
            ('ref_lat', 'ref_lon', 'ref_alt', 'x', 'y', 'z')):
        raise ValueError('PX4 局部参考缺失')
    position = state['global']
    if not position['lat_lon_valid'] or not position['alt_valid']:
        raise ValueError('PX4 全局位置无效')
    north, east = project(position['lat'], position['lon'], REFERENCE['latitude_deg'], REFERENCE['longitude_deg'])
    if math.hypot(north, east) > 1000:
        raise ValueError('当前 GPS 不在 Baylands，拒绝使用该地图入口')


def project(latitude: float, longitude: float, ref_lat: float, ref_lon: float) -> tuple[float, float]:
    '''复用冻结 PX4 geo.cpp 的投影公式，返回北、东，单位米。'''
    if not all(isinstance(value, (int, float)) and math.isfinite(value)
               for value in (latitude, longitude, ref_lat, ref_lon)):
        raise ValueError('经纬度必须为有限数')
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError('经纬度越界')
    lat, lon, origin_lat, origin_lon = map(math.radians, (latitude, longitude, ref_lat, ref_lon))
    difference = lon - origin_lon
    angle = math.acos(max(-1, min(1, math.sin(origin_lat) * math.sin(lat)
                      + math.cos(origin_lat) * math.cos(lat) * math.cos(difference))))
    scale = angle / math.sin(angle) if angle else 1.0
    return (scale * (math.cos(origin_lat) * math.sin(lat)
            - math.sin(origin_lat) * math.cos(lat) * math.cos(difference)) * EARTH_RADIUS_M,
            scale * math.cos(lat) * math.sin(difference) * EARTH_RADIUS_M)


def prepare_target(body: dict, state: dict) -> dict:
    '''校验用户标记并生成可见的坐标上下文，不派发飞行命令。'''
    validate_state(state)
    latitude, longitude, altitude = (float(body[key]) for key in ('latitude', 'longitude', 'altitude'))
    name = body.get('name', '')
    if not isinstance(name, str):
        raise TypeError('标记名称必须为文本')
    name = name.strip()
    if not name or len(name) > 80 or not math.isfinite(altitude) or not 0 < altitude <= 30:
        raise ValueError('标记名称须为 1–80 字，高度须在 0–30 米内')
    local = state['local']
    north, east = project(latitude, longitude, local['ref_lat'], local['ref_lon'])
    if math.hypot(north, east) > 300:
        raise ValueError('首轮地图任务仅支持局部原点 300 米范围内的观察点')
    return {'name': name, 'latitude': latitude, 'longitude': longitude,
            'north_m': round(north, 3), 'east_m': round(east, 3), 'altitude_m': altitude,
            'reference_key': reference_key(state)}
