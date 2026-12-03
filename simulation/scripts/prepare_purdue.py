'''校验冻结的普渡校园资源，为独立 Gazebo 地面核对准备模型路径。'''
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    '''默认离线校验，显式 --fetch 才下载已固定的校园资源。'''
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch', action='store_true')
    arguments = parser.parse_args()
    try:
        print(json.dumps(prepare(arguments.fetch), ensure_ascii=False))
    except (OSError, ValueError, KeyError, ET.ParseError,
            zipfile.BadZipFile, subprocess.SubprocessError) as error:
        print(f'Purdue preparation failed: {error}', file=sys.stderr)
        raise SystemExit(1) from error


def prepare(fetch: bool) -> dict:
    '''校验归档和全部解压内容，返回独立世界路径及尚未核对的接线状态。'''
    manifest = json.loads((ROOT / 'configs/purdue/resources.json').read_text())
    resources = ROOT / 'artifacts/purdue/source'
    archive = resources / manifest['archive']
    if not archive.is_file() and fetch:
        resources.mkdir(parents=True, exist_ok=True)
        partial = archive.with_suffix('.zip.part')
        subprocess.run([
            'curl', '--fail', '--location', '--retry', '2', '--continue-at', '-',
            '--connect-timeout', '10', '--max-time', '300',
            '--output', str(partial), manifest['url']], check=True)
        validate_archive(partial, manifest)
        partial.replace(archive)
    if not archive.is_file():
        raise ValueError('校园归档缺失；先运行 prepare_purdue.py --fetch')
    validate_archive(archive, manifest)
    models = ROOT / 'artifacts/purdue/models'
    model = models / manifest['model_name']
    with zipfile.ZipFile(archive) as source:
        for entry in source.infolist():
            target = models / entry.filename
            if not target.resolve().is_relative_to(model.resolve()):
                raise ValueError('校园归档包含模型目录之外的路径')
            if entry.is_dir():
                continue
            contents = source.read(entry)
            if not target.is_file() or target.read_bytes() != contents:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(contents)
    description = ET.parse(model / manifest['model_sdf']).getroot()
    for mesh in description.findall('.//mesh/uri'):
        prefix = f'model://{manifest["model_name"]}/'
        if not mesh.text or not mesh.text.startswith(prefix):
            raise ValueError('校园网格引用超出已锁定模型')
        target = model / mesh.text.removeprefix(prefix)
        if not target.resolve().is_relative_to(model.resolve()) or not target.is_file():
            raise ValueError(f'校园网格缺失或越界: {mesh.text}')
    world = ROOT / 'simulation/worlds/purdue.sdf'
    validate_world(world, manifest)
    return {
        'world_path': str(world), 'world_name': 'purdue',
        'resource_path': str(models), 'required_entities': ['campus'],
        'source_commit': manifest['commit'], 'archive_sha256': manifest['sha256'],
        'world_sha256': hashlib.sha256(world.read_bytes()).hexdigest(),
        'reference': manifest['reference'], 'spawn_pose': manifest['spawn_pose'],
        'model_pose': manifest.get('model_pose'),
        'flight_ready': False, 'map_ready': False,
    }


def validate_world(path: Path, manifest: dict) -> None:
    '''拒绝世界文件与来源清单中的地理参考或模型变换不一致。'''
    root = ET.parse(path).getroot()
    reference = manifest['reference']
    if reference is not None:
        world_reference = root.find('world/spherical_coordinates')
        if world_reference is None:
            raise ValueError('校园世界缺少已配置的地理参考')
        for key in ('latitude_deg', 'longitude_deg', 'elevation'):
            value = world_reference.findtext(key)
            if value is None or float(value) != reference[key]:
                raise ValueError(f'校园世界地理参考与清单不一致: {key}')
    model_pose = manifest.get('model_pose')
    if model_pose is not None:
        pose = root.findtext('world/include/pose')
        if pose is None or [float(value) for value in pose.split()] != model_pose:
            raise ValueError('校园世界模型位姿与清单不一致')


def validate_archive(path: Path, manifest: dict) -> None:
    '''拒绝长度、SHA256 或上游 Git blob 标识不匹配的资源。'''
    contents = path.read_bytes()
    if len(contents) != manifest['bytes']:
        raise ValueError('校园归档长度不匹配')
    if hashlib.sha256(contents).hexdigest() != manifest['sha256']:
        raise ValueError('校园归档 SHA256 不匹配')
    header = b'blob ' + str(len(contents)).encode() + b'\0'
    if hashlib.sha1(header + contents).hexdigest() != manifest['git_blob']:
        raise ValueError('校园归档 Git blob 不匹配')


if __name__ == '__main__':
    main()
