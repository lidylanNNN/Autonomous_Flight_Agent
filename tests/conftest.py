'''加载跨进程与 SITL 共用的测试辅助模块。'''
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for directory in ('integration/agent_round', 'sitl/vehicle', 'ros/vehicle'):
    sys.path.insert(0, str(Path(__file__).parent / directory))
