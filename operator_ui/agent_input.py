'''以 JSON 行承载浏览器原文，复用实际 ros_agent_srv 主循环。'''
import json
import os
import sys
from uuid import uuid4

from agent.entrypoints.ros_agent_srv import main


def read_human(prompt: str) -> str:
    '''发送程序提示对应的等待位置和一次性凭据，完整读取 JSON 编码原文。'''
    print(prompt, flush=True)
    parts = prompt.split()
    kind = {'目标>': 'goal', '回答': 'answer', '确认': 'confirm'}.get(parts[0])
    if kind is None:
        raise ValueError('未知的主循环输入提示，请核对安装版本')
    waiting = {'kind': kind, 'id': None if kind == 'goal' else parts[1], 'token': uuid4().hex}
    os.write(int(os.environ['AFA_UI_READY_FD']), (json.dumps(waiting)+'\n').encode())
    line = sys.stdin.readline()
    if not line:
        raise EOFError
    value = json.loads(line)
    if not isinstance(value, str):
        raise TypeError('任务必须为文本')
    return value


if __name__ == '__main__':
    main(input_reader=read_human)
