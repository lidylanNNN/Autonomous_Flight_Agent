'''只验证资源拒绝与离线准备，不替代 Gazebo/SITL 验证。'''
from __future__ import annotations

import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

test_temp_spec = importlib.util.spec_from_file_location(
    'prepare_baylands', Path(__file__).resolve().parents[1] / 'simulation/scripts/prepare_baylands.py')
prepare_baylands = importlib.util.module_from_spec(test_temp_spec)
test_temp_spec.loader.exec_module(prepare_baylands)


@pytest.fixture
def test_temp_resources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, dict]:
    '''构造小型本地归档，替换外部资产而保留实际准备函数。'''
    monkeypatch.setattr(prepare_baylands, 'ROOT', tmp_path)
    monkeypatch.setenv('PX4_ROOT', str(tmp_path / 'px4'))
    test_temp_world = tmp_path / 'px4/Tools/simulation/gz/worlds/baylands.sdf'
    test_temp_world.parent.mkdir(parents=True)
    test_temp_world.write_text('<sdf><world><spherical_coordinates><latitude_deg>37</latitude_deg>'
        '<longitude_deg>-122</longitude_deg><elevation>38</elevation></spherical_coordinates></world></sdf>')
    test_temp_archive = tmp_path / 'artifacts/baylands/resources/test_temp_model.zip'
    test_temp_archive.parent.mkdir(parents=True)
    with zipfile.ZipFile(test_temp_archive, 'w') as test_temp_zip:
        test_temp_zip.writestr('model.sdf', '<sdf/>')
    test_temp_manifest = {'world_sha256': hashlib.sha256(test_temp_world.read_bytes()).hexdigest(),
        'models': [{'name': 'test_temp_model', 'archive': test_temp_archive.name,
                    'sha256': hashlib.sha256(test_temp_archive.read_bytes()).hexdigest()}]}
    (tmp_path / 'configs/baylands').mkdir(parents=True)
    (tmp_path / 'configs/baylands/resources.json').write_text(json.dumps(test_temp_manifest))
    return test_temp_archive, test_temp_manifest


def test_temp_corrupted_archive_rejected(test_temp_resources: tuple[Path, dict]) -> None:
    '''发现磁盘上截断或损坏归档仍被当作完整场景的错误。'''
    test_temp_archive, _ = test_temp_resources
    test_temp_archive.write_bytes(test_temp_archive.read_bytes()[:10])
    with pytest.raises(ValueError, match='归档哈希不匹配'):
        prepare_baylands.prepare(False)


def test_temp_offline_cache_repaired(test_temp_resources: tuple[Path, dict]) -> None:
    '''发现完整 ZIP 存在但已展开模型损坏时仍通过校验的错误。'''
    prepare_baylands.prepare(False)
    test_temp_model = (prepare_baylands.ROOT /
        'artifacts/baylands/fuel_cache/fuel.gazebosim.org/openrobotics/models/test_temp_model/3/model.sdf')
    test_temp_model.write_text('corrupted')
    prepare_baylands.prepare(False)
    assert test_temp_model.read_text() == '<sdf/>'
