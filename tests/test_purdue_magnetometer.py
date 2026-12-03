'''验证校园修复准备会拒绝未知 PX4 基线或源码，避免覆盖外部工作。'''
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

test_temp_spec = importlib.util.spec_from_file_location(
    'prepare_purdue_magnetometer',
    Path(__file__).resolve().parents[1] / 'simulation/scripts/prepare_purdue_magnetometer.py')
prepare_purdue_magnetometer = importlib.util.module_from_spec(test_temp_spec)
test_temp_spec.loader.exec_module(prepare_purdue_magnetometer)


def test_temp_wrong_px4_base_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    '''基线变化时在任何补丁、编译或模型准备之前拒绝。'''
    test_temp_config = tmp_path / 'configs/purdue'
    test_temp_config.mkdir(parents=True)
    (test_temp_config / 'magnetometer.json').write_text(json.dumps({'px4_commit': 'expected'}))
    monkeypatch.setattr(prepare_purdue_magnetometer, 'ROOT', tmp_path)
    monkeypatch.setattr(prepare_purdue_magnetometer.subprocess, 'check_output',
                        lambda *args, **kwargs: 'unexpected\n')
    with pytest.raises(ValueError, match='基线'):
        prepare_purdue_magnetometer.prepare(False, True)
    assert not (tmp_path / 'artifacts').exists()


def test_temp_changed_source_rejected(tmp_path: Path) -> None:
    '''同长度改动也必须被哈希校验拒绝，不能仅凭路径认为来源正确。'''
    test_input_source = tmp_path / 'test_temp_source.cc'
    test_input_source.write_text('original')
    expected_output_hash = prepare_purdue_magnetometer.digest(test_input_source)
    test_input_source.write_text('modified')
    with pytest.raises(ValueError, match='SHA256'):
        prepare_purdue_magnetometer.verify(test_input_source, expected_output_hash)
