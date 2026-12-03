'''校验校园准备脚本的拒绝边界；小型归档不替代真实 Gazebo 加载证据。'''
from __future__ import annotations

import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

test_temp_spec = importlib.util.spec_from_file_location(
    'prepare_purdue', Path(__file__).resolve().parents[1] / 'simulation/scripts/prepare_purdue.py')
prepare_purdue = importlib.util.module_from_spec(test_temp_spec)
test_temp_spec.loader.exec_module(prepare_purdue)


@pytest.fixture
def test_temp_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    '''只替换外部模型和根目录，保留真实准备与归档校验逻辑。'''
    monkeypatch.setattr(prepare_purdue, 'ROOT', tmp_path)
    for test_temp_path in ('configs/purdue', 'artifacts/purdue/source', 'simulation/worlds'):
        (tmp_path / test_temp_path).mkdir(parents=True)
    (tmp_path / 'simulation/worlds/purdue.sdf').write_text('<sdf/>')
    return tmp_path


def test_temp_archive(test_input_root: Path, test_input_member: str) -> Path:
    '''构造正常或越界的小归档，并为测试输入生成一致的来源锁。'''
    test_temp_path = test_input_root / 'artifacts/purdue/source/purdue.zip'
    with zipfile.ZipFile(test_temp_path, 'w') as test_temp_zip:
        test_temp_zip.writestr(test_input_member, '<sdf/>')
    test_temp_contents = test_temp_path.read_bytes()
    test_temp_header = b'blob ' + str(len(test_temp_contents)).encode() + b'\0'
    test_temp_manifest = {
        'archive': 'purdue.zip', 'bytes': len(test_temp_contents),
        'sha256': hashlib.sha256(test_temp_contents).hexdigest(),
        'git_blob': hashlib.sha1(test_temp_header + test_temp_contents).hexdigest(),
        'model_name': 'purdue', 'model_sdf': 'purdue.sdf',
        'commit': 'test_temp_commit', 'reference': None, 'spawn_pose': None,
    }
    (test_input_root / 'configs/purdue/resources.json').write_text(json.dumps(test_temp_manifest))
    return test_temp_path


test_temp_archive.__test__ = False


def test_temp_missing_archive_rejected(test_temp_root: Path) -> None:
    '''离线资源缺失时拒绝准备，不能默默发起网络下载。'''
    test_temp_path = test_temp_archive(test_temp_root, 'purdue/purdue.sdf')
    test_temp_path.unlink()
    with pytest.raises(ValueError, match='归档缺失'):
        prepare_purdue.prepare(False)


def test_temp_changed_archive_rejected(test_temp_root: Path) -> None:
    '''同长度字节篡改必须触发哈希拒绝，不能仅检查文件存在或长度。'''
    test_temp_path = test_temp_archive(test_temp_root, 'purdue/purdue.sdf')
    test_temp_contents = bytearray(test_temp_path.read_bytes())
    test_temp_contents[-1] ^= 1
    test_temp_path.write_bytes(test_temp_contents)
    with pytest.raises(ValueError, match='SHA256'):
        prepare_purdue.prepare(False)


def test_temp_archive_escape_rejected(test_temp_root: Path) -> None:
    '''即使来源锁匹配也不能将归档成员写到校园模型目录之外。'''
    test_temp_archive(test_temp_root, '../test_temp_escape')
    with pytest.raises(ValueError, match='模型目录之外'):
        prepare_purdue.prepare(False)
    assert not (test_temp_root / 'artifacts/purdue/test_temp_escape').exists()


def test_temp_repair_preserves_not_ready(test_temp_root: Path) -> None:
    '''展开文件损坏后从归档修复；资源可用不能自动升级为地图或飞行就绪。'''
    test_temp_archive(test_temp_root, 'purdue/purdue.sdf')
    prepare_purdue.prepare(False)
    test_temp_model = test_temp_root / 'artifacts/purdue/models/purdue/purdue.sdf'
    test_temp_model.write_text('corrupted')
    test_temp_result = prepare_purdue.prepare(False)
    assert test_temp_model.read_text() == '<sdf/>'
    assert test_temp_result['reference'] is None
    assert test_temp_result['spawn_pose'] is None
    assert test_temp_result['flight_ready'] is False
    assert test_temp_result['map_ready'] is False


@pytest.mark.parametrize('test_input_field', ['reference', 'model_pose'])
def test_temp_world_registration_mismatch_rejected(
    test_temp_root: Path, test_input_field: str,
) -> None:
    '''阻止世界位姿或经纬度改动后，准备入口仍返回旧清单中的导航参考。'''
    test_temp_archive(test_temp_root, 'purdue/purdue.sdf')
    test_temp_path = test_temp_root / 'configs/purdue/resources.json'
    test_temp_manifest = json.loads(test_temp_path.read_text())
    test_temp_manifest['reference'] = {'latitude_deg': 40, 'longitude_deg': -86, 'elevation': 0}
    test_temp_manifest['model_pose'] = [-36, -1.6, 3.5, 0, 0, 0]
    test_temp_world = '<sdf><world><spherical_coordinates><latitude_deg>40</latitude_deg>' \
        '<longitude_deg>-86</longitude_deg><elevation>0</elevation></spherical_coordinates>' \
        '<include><pose>-36 -1.6 3.5 0 0 0</pose></include></world></sdf>'
    if test_input_field == 'reference':
        test_temp_world = test_temp_world.replace('<latitude_deg>40', '<latitude_deg>41')
    else:
        test_temp_world = test_temp_world.replace('<pose>-36 ', '<pose>-40 ')
    test_temp_path.write_text(json.dumps(test_temp_manifest))
    (test_temp_root / 'simulation/worlds/purdue.sdf').write_text(test_temp_world)
    with pytest.raises(ValueError, match='不一致'):
        prepare_purdue.prepare(False)
