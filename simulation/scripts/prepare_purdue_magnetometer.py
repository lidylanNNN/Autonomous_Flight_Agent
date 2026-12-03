'''准备校园局部磁力计修复，校验冻结 PX4 补丁并隔离模型和参数。'''
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    '''显式选项才下载源码或修改外部 PX4；默认只准备校园本地资源。'''
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch', action='store_true')
    parser.add_argument('--apply-px4', action='store_true')
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.fetch, args.apply_px4)))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f'Purdue magnetometer preparation failed: {error}', file=sys.stderr)
        raise SystemExit(1) from error


def prepare(fetch: bool, apply_px4: bool) -> dict[str, str]:
    '''验证版本与补丁，编译局部插件，并生成标准单位的模型副本。'''
    lock = json.loads((ROOT / 'configs/purdue/magnetometer.json').read_text())
    px4 = Path(os.environ.get('PX4_ROOT', Path.home() / 'PX4-Autopilot'))
    commit = subprocess.check_output(['git', '-C', str(px4), 'rev-parse', 'HEAD'], text=True).strip()
    if commit != lock['px4_commit']:
        raise ValueError('PX4 基线不是已锁定版本')
    bridge = px4 / 'src/modules/simulation/gz_bridge/GZBridge.cpp'
    patch = ROOT / 'simulation/patches/px4-gz-magnetometer.patch'
    verify(patch, lock['patch_sha256'])
    if digest(bridge) == lock['px4_original_sha256'] and apply_px4:
        subprocess.run(['git', '-C', str(px4), 'apply', '--check', str(patch)], check=True)
        subprocess.run(['git', '-C', str(px4), 'apply', str(patch)], check=True)
    verify(bridge, lock['px4_fixed_sha256'])
    version = subprocess.check_output(['pkg-config', '--modversion', 'gz-sim8'], text=True).strip()
    if version != lock['gazebo_version']:
        raise ValueError(f'Gazebo ABI 版本不匹配: {version}')
    cache = ROOT / 'artifacts/purdue/magnetometer'
    source = cache / 'source'
    source.mkdir(parents=True, exist_ok=True)
    for name, entry in lock['gazebo_sources'].items():
        path = source / name
        if not path.exists() and fetch:
            partial = path.with_suffix('.part')
            subprocess.run(['curl', '--fail', '--location', '--max-time', '30',
                            entry['url'], '-o', str(partial)], check=True)
            verify(partial, entry['sha256'])
            partial.replace(path)
        verify(path, entry['sha256'])
    code = (source / 'Magnetometer.cc').read_text()
    for axis in ('lat', 'lon'):
        old = f'static_cast<int>({axis} / SAMPLING_RES)'
        if code.count(old) != 1:
            raise ValueError('Gazebo 取整补丁位置不唯一')
        code = code.replace(old, f'std::floor({axis} / SAMPLING_RES)')
    code = '#include <cmath>\n' + code
    fixed = source / 'Magnetometer_fixed.cc'
    library = cache / 'libafa-purdue-magnetometer.so'
    if not library.exists() or not fixed.exists() or fixed.read_text() != code:
        fixed.write_text(code)
        flags = shlex.split(subprocess.check_output([
            'pkg-config', '--cflags', '--libs', 'gz-sim8',
            'gz-sensors8-magnetometer', 'gz-plugin2-register'], text=True))
        partial = library.with_suffix('.part.so')
        subprocess.run(['g++', '-shared', '-fPIC', '-O2', str(fixed),
                        '-o', str(partial), *flags], check=True)
        partial.replace(library)
    original = px4 / 'Tools/simulation/gz/models/x500_base'
    verify(original / 'model.sdf', lock['x500_base_sha256'])
    model_path = cache / 'models'
    target = model_path / 'x500_base'
    if not target.exists():
        shutil.copytree(original, target)
    model = ET.fromstring((original / 'model.sdf').read_bytes())
    noise = model.findall(".//sensor[@type='magnetometer']/magnetometer/*/noise/stddev")
    if len(noise) != 3:
        raise ValueError('磁力计噪声字段数量不匹配')
    for value in noise:
        value.text = str(float(value.text) * 1e-4)
    ET.ElementTree(model).write(target / 'model.sdf', encoding='unicode')
    rootfs = ROOT / 'artifacts/purdue/px4_rootfs'
    rootfs.mkdir(parents=True, exist_ok=True)
    return {'plugin_path': str(cache), 'model_path': str(model_path), 'rootfs': str(rootfs)}


def digest(path: Path) -> str:
    '''读取文件 SHA256；资源缺失或不可读时拒绝继续。'''
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(path: Path, expected: str) -> None:
    '''拒绝未知来源或被修改的文件，避免覆盖已有工作。'''
    if digest(path) != expected:
        raise ValueError(f'SHA256 不匹配: {path}')


if __name__ == '__main__':
    main()
