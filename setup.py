'''供 colcon 安装统一 Python 分发包；元数据以 pyproject 为准。'''
from setuptools import setup

distribution = setup(data_files=[
    ('share/ament_index/resource_index/packages', ['resource/autonomous_flight_agent']),
    ('share/autonomous_flight_agent', ['package.xml']),
    ('share/autonomous_flight_agent/config', [
        'agent/config/atomic_action_library.yaml', 'map/config/places.json',
        'map/config/places.sha256']),
])

# Jazzy 的 colcon 用 literal_eval 读取 setup 元数据，不能解析 SpecifierSet 的 repr。
# 仅规范化读取结果；Python 版本约束仍由 pyproject 和安装器执行。
distribution.python_requires = str(distribution.python_requires)
distribution.metadata.python_requires = str(distribution.metadata.python_requires)
