#!/usr/bin/python3
'''在未运行 PX4 的校园预备阶段切换三种人物场景，并核对实际状态。'''
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENTITY = 'purdue_person'


def main() -> None:
    '''仅向操作者返回场景配置结果，不创建 Agent、检测器或飞行对象。'''
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scene', choices=('empty', 'roof', 'ground'))
    args = parser.parse_args()
    try:
        print(json.dumps(configure(args.scene), ensure_ascii=False))
    except (OSError, ValueError, KeyError, ET.ParseError, subprocess.SubprocessError) as error:
        print(f'Purdue scene failed: {error}', file=sys.stderr)
        raise SystemExit(1) from error


def configure(scene: str) -> dict:
    '''校验资源和世界后重置自身实体，待真实数量及位姿匹配才返回。'''
    px4 = subprocess.run(['pgrep', '-x', 'px4'], capture_output=True, check=False)
    if px4.returncode != 1:
        raise ValueError('PX4 正在运行或进程检查失败；只允许仿真预备阶段切换')
    subprocess.run(['sha256sum', '--check', '--status', 'resources.sha256'],
                   cwd=ROOT / 'configs/m6', check=True)
    config = json.loads((ROOT / 'configs/purdue/people.json').read_text())
    if config['schema_version'] != 1 or set(config['scenes']) != {'empty', 'roof', 'ground'}:
        raise ValueError('校园人物配置版本或场景集合不匹配')
    pose = config['scenes'][scene]
    if pose is not None and (len(pose) != 6 or not all(math.isfinite(x) for x in pose)
                             or pose[3:5] != [0, 0]):
        raise ValueError('人物位姿必须为有限水平站立姿态')
    models = query_scene()
    if ENTITY in models:
        service('remove', 'gz.msgs.Entity', f'name: "{ENTITY}" type: MODEL')
    wait_for(None)
    if pose is not None:
        xml = person_sdf(pose)
        service('create', 'gz.msgs.EntityFactory',
                f'sdf: {json.dumps(xml)} allow_renaming: false')
        wait_for(pose)
    return {'world': 'purdue', 'scene': scene, 'place_id': config['place_id'],
            'entity': ENTITY if pose is not None else None,
            'person_cnt': int(pose is not None), 'pose_enu': pose,
            'scope': 'simulation preparation only; not Agent or detector input'}


def service(operation: str, request_type: str, request: str,
            reply_type: str = 'gz.msgs.Boolean') -> str:
    '''有界调用真实 Gazebo 服务；拒绝超时、失败或非肯定的修改响应。'''
    result = subprocess.run([
        'gz', 'service', '-s', '/world/purdue/' + operation,
        '--reqtype', request_type, '--reptype', reply_type,
        '--timeout', '3000', '--req', request], capture_output=True, text=True,
        check=True, timeout=5)
    if reply_type == 'gz.msgs.Boolean' and result.stdout.strip() != 'data: true':
        raise ValueError(f'Gazebo 未接受 {operation}: {result.stdout}')
    return result.stdout


def query_scene() -> dict[str, tuple[float, ...]]:
    '''解析实际顶层模型，拒绝非校园或存在未知模型的世界。'''
    from google.protobuf import text_format
    from gz.msgs10.scene_pb2 import Scene
    message = Scene()
    try:
        text_format.Parse(service('scene/info', 'gz.msgs.Empty', '', 'gz.msgs.Scene'), message)
    except text_format.ParseError as error:
        raise ValueError('Gazebo 场景响应无法解析') from error
    models = {}
    for model in message.model:
        p, q = model.pose.position, model.pose.orientation
        if model.name in models:
            raise ValueError('世界存在重复模型名')
        models[model.name] = (p.x, p.y, p.z, q.x, q.y, q.z, q.w)
    supported_vehicles = {'x500_mono_cam_0', 'x500_gimbal_0'}
    if ('campus' not in models or len(set(models) & supported_vehicles) > 1
            or set(models) - ({'campus', ENTITY} | supported_vehicles)):
        raise ValueError('不是预期校园世界，或存在未知模型；拒绝清理其他实体')
    return models


def wait_for(pose: list[float] | None) -> None:
    '''等待实体真正消失或达到配置位姿，不把服务接收当作重置完成。'''
    deadline = time.monotonic() + 8
    while True:
        actual = query_scene().get(ENTITY)
        if pose is None and actual is None:
            return
        if pose is not None and actual is not None:
            position_ok = math.dist(actual[:3], pose[:3]) < 0.001
            quaternion = (0, 0, math.sin(pose[5] / 2), math.cos(pose[5] / 2))
            orientation_ok = abs(sum(a*b for a, b in zip(actual[3:], quaternion))) > 1-1e-6
            if position_ok and orientation_ok:
                return
        if time.monotonic() >= deadline:
            raise ValueError('人物实体数量或位姿未达到配置，等待超时')
        time.sleep(0.1)


def person_sdf(pose: list[float]) -> str:
    '''展开原人物模型，用绝对资源 URI 避免依赖服务端的模型搜索路径。'''
    directory = ROOT / 'configs/m6/models/person_standing'
    model = ET.parse(directory / 'model.sdf').getroot().find('model')
    model.set('name', ENTITY)
    ET.SubElement(model, 'static').text = 'true'
    ET.SubElement(model, 'pose').text = ' '.join(map(str, pose))
    for uri in model.findall('.//uri'):
        relative = uri.text.removeprefix('model://person_standing/')
        path = (directory / relative).resolve(strict=True)
        if not path.is_relative_to(directory.resolve()):
            raise ValueError('人物资源 URI 越界')
        uri.text = path.as_uri()
    sdf = ET.Element('sdf', version='1.9')
    sdf.append(model)
    return ET.tostring(sdf, encoding='unicode')


if __name__ == '__main__':
    main()
