'''本地 UI 到既有 Agent 输入入口的薄桥，不包含规划或飞行逻辑。'''
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock, Thread


class AgentBridge:
    '''由 HTTP 服务持有一个真实入口进程，按入口等待状态接受原文。'''

    def __init__(self, root: Path, run_dir: Path | None) -> None:
        '''保存路径与进程锁，不自动启动入口或模型。'''
        self.root, self.run_dir = root, run_dir
        self.process: subprocess.Popen[str] | None = None
        self.ready = False
        self.waiting: dict | None = None
        self.input_error: str | None = None
        self.lock = Lock()
        self.log = None

    def status(self) -> dict:
        '''读取真实入口状态，不以进程存活代替飞行服务健康。'''
        with self.lock:
            active = self.process is not None and self.process.poll() is None
            return {'enabled': self.run_dir is not None, 'active': active,
                    'ready': active and self.ready,
                    'waiting': self.waiting if active and self.ready else None, 'error': self.input_error,
                    'run_id': str(self.run_dir.relative_to(self.root / 'artifacts')) if self.run_dir else None}

    def start(self) -> None:
        '''仅在明确配置的本轮环境目录中创建实际 Agent 主循环。'''
        with self.lock:
            if self.run_dir is None:
                raise ValueError('未配置实时环境')
            if self.process is not None:
                raise ValueError('该入口会话已经启动，请继续使用当前会话')
            self.run_dir.mkdir(parents=True, exist_ok=True)
            read_fd, write_fd = os.pipe()
            env = dict(os.environ, AFA_UI_READY_FD=str(write_fd))
            env.pop('FLIGHT_LLM_API_KEY', None)
            self.log = (self.run_dir / 'agent_console.log').open('w')
            command = [sys.executable, str(self.root / 'operator_ui/agent_input.py'),
                '--ros-args', '-p', f'agent_trace_path:={self.run_dir / "agent.jsonl"}',
                '-p', f'behavior_result_dir:={self.run_dir / "behavior_results"}']
            try:
                self.process = subprocess.Popen(command, cwd=self.root, env=env, stdin=subprocess.PIPE,
                    stdout=self.log, stderr=subprocess.STDOUT, text=True, pass_fds=(write_fd,))
            except BaseException:
                os.close(read_fd)
                self.log.close()
                raise
            finally:
                os.close(write_fd)
            Thread(target=self._watch_ready, args=(read_fd,), daemon=True).start()

    def send(self, request: dict) -> None:
        '''核对会话和当前等待凭据后消费一次输入，旧回答或确认不得排队重放。'''
        with self.lock:
            if self.process is None or self.process.poll() is not None or not self.ready or self.waiting is None:
                raise ValueError('入口未就绪或正在执行，未发送输入')
            waiting = self.waiting
            run_id = str(self.run_dir.relative_to(self.root / 'artifacts'))
            if (request.get('run_id') != run_id or request.get('token') != waiting['token']
                    or request.get('kind') != waiting['kind'] or request.get('id') != waiting['id']):
                raise ValueError('等待位置已变化，请刷新后重新提交')
            kind, text, choice = waiting['kind'], request.get('text', ''), request.get('choice')
            if kind == 'confirm':
                if choice not in {'confirm', 'reject'}:
                    raise ValueError('请选择确认或拒绝本轮动作')
                forwarded = f'{"确认" if choice == "confirm" else "拒绝"} {waiting["id"]}'
            elif kind == 'answer' and choice == 'cancel':
                forwarded = f'取消 {waiting["id"]}'
            else:
                if not isinstance(text, str) or not text.strip() or len(text.encode('utf-8')) > 8000:
                    raise ValueError('请输入不超过 8000 字节的非空内容')
                if choice is not None:
                    raise ValueError('输入操作无效')
                forwarded = f'回答 {waiting["id"]} {text}' if kind == 'answer' else text
            assert self.process.stdin is not None and self.run_dir is not None
            self.ready, self.waiting = False, None
            with (self.run_dir / 'human_inputs.jsonl').open('a') as stream:
                stream.write(json.dumps({'recorded_at': datetime.now(UTC).isoformat(),
                    'kind': kind, 'text': text, 'choice': choice, 'id': waiting['id'],
                    'token': waiting['token'], 'forwarded_text': forwarded}, ensure_ascii=False)+'\n')
            self.process.stdin.write(json.dumps(forwarded, ensure_ascii=False)+'\n')
            self.process.stdin.flush()

    def close(self) -> None:
        '''关闭入口 stdin；不把退出会话称作急停或返航。'''
        with self.lock:
            if self.process is not None and self.process.stdin is not None:
                self.process.stdin.close()
            if self.log is not None:
                self.log.close()
            self.ready = False

    def _watch_ready(self, read_fd: int) -> None:
        '''只接受专用管道的完整等待通知，模型日志不能使输入就绪。'''
        try:
            with os.fdopen(read_fd) as stream:
                for line in stream:
                    waiting = json.loads(line)
                    if (not isinstance(waiting, dict) or waiting.get('kind') not in {'goal', 'answer', 'confirm'}
                            or not isinstance(waiting.get('token'), str) or not waiting['token']):
                        raise ValueError('就绪通知无效')
                    if waiting['kind'] != 'goal':
                        events = []
                        for raw in (self.run_dir / 'agent.jsonl').read_text().splitlines():
                            try:
                                row = json.loads(raw)
                            except json.JSONDecodeError:
                                continue
                            if row.get('type') == 'agent_control':
                                events.append(row['event'])
                        event = events[-1]
                        field, status = ('question_id', 'WAITING_FOR_ANSWER') if waiting['kind'] == 'answer' else ('task_id', 'AWAITING_CONFIRMATION')
                        if event['status'] != status or event[field] != waiting.get('id'):
                            raise ValueError('等待通知与主循环记录不一致')
                        waiting.update(goal_id=event['goal_id'], human=event['human_input'],
                                       message=event.get('question', event.get('message', '')),
                                       actions=event.get('actions', []))
                    with self.lock:
                        self.waiting, self.ready = waiting, True
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            self.input_error = f'输入通道不可用：{error}'
        finally:
            with self.lock:
                self.ready, self.waiting = False, None
