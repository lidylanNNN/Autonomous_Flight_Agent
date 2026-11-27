'''校验固定 Baylands 官方资源并准备项目内的 Gazebo Fuel 缓存。'''
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    '''默认只校验本地资源，显式 --fetch 才访问官方服务器。'''
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch', action='store_true')
    arguments = parser.parse_args()
    try:
        print(json.dumps(prepare(arguments.fetch)))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile,
            subprocess.SubprocessError, ET.ParseError) as error:
        print(f'Baylands preparation failed: {error}', file=sys.stderr)
        raise SystemExit(1) from error


def prepare(fetch: bool) -> dict:
    '''校验来源锁、模型文件及世界地理参考，返回正式启动参数。'''
    manifest = json.loads((ROOT / 'configs/baylands/resources.json').read_text())
    world = Path(os.environ.get('PX4_ROOT', str(Path.home() / 'PX4-Autopilot')))
    world /= 'Tools/simulation/gz/worlds/baylands.sdf'
    if hashlib.sha256(world.read_bytes()).hexdigest() != manifest['world_sha256']:
        raise ValueError('冻结 PX4 的 Baylands 世界文件不匹配')
    cache = ROOT / 'artifacts/baylands/fuel_cache'
    aliases = ROOT / 'artifacts/baylands/models'
    aliases.mkdir(parents=True, exist_ok=True)
    resources = ROOT / 'artifacts/baylands/resources'
    resources.mkdir(parents=True, exist_ok=True)
    for model in manifest['models']:
        archive = resources / model['archive']
        if fetch and not archive.exists():
            partial = archive.with_suffix('.zip.part')
            subprocess.run(['curl', '--fail', '--location', '--retry', '2',
                            '--continue-at', '-', '--max-time', '600', '--output',
                            str(partial), model['url']], check=True)
            if hashlib.sha256(partial.read_bytes()).hexdigest() != model['sha256']:
                raise ValueError(f'下载哈希不匹配: {model["name"]}')
            partial.replace(archive)
        if not archive.is_file():
            raise ValueError(f'缺少 {archive}; 请运行 prepare_baylands.py --fetch')
        if hashlib.sha256(archive.read_bytes()).hexdigest() != model['sha256']:
            raise ValueError(f'归档哈希不匹配: {model["name"]}')
        destination = cache / 'fuel.gazebosim.org/openrobotics/models' / model['name'] / '3'
        with zipfile.ZipFile(archive) as source:
            for entry in source.infolist():
                target = destination / entry.filename
                if not target.resolve().is_relative_to(destination.resolve()):
                    raise ValueError('模型归档包含越界路径')
                if entry.is_dir():
                    continue
                if not target.is_file() or zlib.crc32(target.read_bytes()) != entry.CRC:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(source.read(entry))
        ET.parse(destination / 'model.sdf')
        alias = aliases / model['name']
        if alias.is_symlink() and alias.resolve() != destination.resolve():
            raise ValueError(f'模型别名指向错误: {alias}')
        if not alias.exists():
            alias.symlink_to(destination, target_is_directory=True)
    reference = ET.parse(world).getroot().find('world/spherical_coordinates')
    if reference is None:
        raise ValueError('世界缺少地理参考')
    return {'world_path': str(world), 'fuel_cache_path': str(cache), 'resource_path': str(aliases),
            'world_name': 'baylands', 'required_entities': ['park'],
            'reference': {key: float(reference.findtext(key)) for key in
                          ('latitude_deg', 'longitude_deg', 'elevation')}}


if __name__ == '__main__':
    main()
