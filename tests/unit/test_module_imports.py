'''在全新解释器中检查迁移后的公共模块不会因导入顺序循环。'''
import subprocess
import sys

import pytest


@pytest.mark.parametrize('test_input_modules', [
    ('tracing', 'safety.contracts.safety_model', 'safety.workflows.execution_gate'),
    ('safety.workflows.execution_gate', 'tracing'),
])
def test_temp_public_import_order(test_input_modules: tuple[str, ...]) -> None:
    '''复现本批发现的 Trace 先导入 Safety 时的循环，不复用 pytest 模块缓存。'''
    subprocess.run(
        [sys.executable, '-c',
         'import importlib, sys; [importlib.import_module(name) for name in sys.argv[1:]]',
         *test_input_modules],
        check=True, capture_output=True, text=True, timeout=10,
    )
