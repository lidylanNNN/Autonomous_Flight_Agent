'''核对场景准备的拒绝边界与真实人物资源展开，不替代 Gazebo 重置证据。'''
import importlib.util
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

test_temp_spec = importlib.util.spec_from_file_location(
    'configure_purdue_scene', Path(__file__).resolve().parents[1]
    / 'simulation/scripts/configure_purdue_scene.py')
configure_purdue_scene = importlib.util.module_from_spec(test_temp_spec)
test_temp_spec.loader.exec_module(configure_purdue_scene)


def test_temp_running_px4_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    '''存在 PX4 时在任何世界查询或修改前拒绝。'''
    monkeypatch.setattr(configure_purdue_scene.subprocess, 'run',
                        lambda *args, **kwargs: subprocess.CompletedProcess([], 0))
    with pytest.raises(ValueError, match='PX4'):
        configure_purdue_scene.configure('roof')


@pytest.mark.parametrize('test_input_scene', [
    'model { name: "other" }',
    'model { name: "campus" } model { name: "unexpected_person" }',
    'invalid response',
])
def test_temp_unknown_world_rejected(test_input_scene: str,
                                    monkeypatch: pytest.MonkeyPatch) -> None:
    '''非校园、额外模型或坏响应不能被当作无人场景。'''
    pytest.importorskip('gz.msgs10.scene_pb2', reason='使用系统 Python 的 Gazebo 消息绑定')
    monkeypatch.setattr(configure_purdue_scene, 'service', lambda *args: test_input_scene)
    with pytest.raises(ValueError):
        configure_purdue_scene.query_scene()


def test_temp_negative_service_reply_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    '''进程退出正常但服务拒绝时，也不能宣称修改成功。'''
    monkeypatch.setattr(configure_purdue_scene.subprocess, 'run', lambda *args, **kwargs:
                        subprocess.CompletedProcess([], 0, stdout='data: false\n'))
    with pytest.raises(ValueError, match='未接受'):
        configure_purdue_scene.service('remove', 'gz.msgs.Entity', '')


def test_temp_person_resource_expansion() -> None:
    '''使用原网格和原尺寸，独立静态姿态及绝对 URI 不依赖服务端模型路径。'''
    test_input_pose = [-266.89, -274.17, 14.12421, 0, 0, 0]
    model = ET.fromstring(configure_purdue_scene.person_sdf(test_input_pose)).find('model')
    assert model.get('name') == 'purdue_person'
    assert model.findtext('static') == 'true'
    assert list(map(float, model.findtext('pose').split())) == test_input_pose
    assert all(uri.text.startswith('file:///') for uri in model.findall('.//uri'))
    assert model.find('.//scale') is None
