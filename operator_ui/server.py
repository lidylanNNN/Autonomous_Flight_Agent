'''仅监听本机的交互界面：真实记录浏览、媒体读取和既有入口输入。'''
from __future__ import annotations

import argparse
import json
import mimetypes
import secrets
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from bridge import AgentBridge
from map_target import REFERENCE, prepare_target, reference_key, validate_state

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / 'artifacts'
STATIC = Path(__file__).resolve().parent
IMAGE_SUFFIXES = {'.png', '.jpg', '.jpeg'}


def read_json(path: Path, default: object = None) -> object:
    '''读取已完成 JSON；写入过程中的文件在下一次刷新重读。'''
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def read_lines(path: Path) -> list[dict]:
    '''读取真实 JSONL，容忍仍在写入的末行。'''
    if not path.exists():
        return []
    result = []
    for line in path.read_text().splitlines():
        try:
            result.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return result


def run_path(run_id: str) -> Path:
    '''限定到 artifacts 子目录，拒绝越界和符号链接逃逸。'''
    path = (ARTIFACTS / run_id).resolve()
    if not path.is_relative_to(ARTIFACTS.resolve()) or path == ARTIFACTS.resolve() or not path.is_dir():
        raise ValueError('记录不存在或路径无效')
    return path


def list_runs(live_dir: Path | None = None) -> list[dict]:
    '''列出已有任务记录，包含 Baylands 会话和校园查询验收记录。'''
    patterns = ('*/agent.jsonl', 'operator_ui/*/agent.jsonl',
                'baylands/*/agent.jsonl', 'baylands/sessions/*/agent.jsonl',
                'purdue/*/test_temp_pytest/*/agent.jsonl',
                'purdue/*/agent.jsonl', 'purdue/*/live/agent.jsonl',
                'purdue/tasks/*/agent.jsonl')
    paths = {path.parent for pattern in patterns for path in ARTIFACTS.glob(pattern)}
    if live_dir is not None:
        paths.add(live_dir)
    return [{'id': str(path.relative_to(ARTIFACTS)), 'updated': path.stat().st_mtime}
            for path in sorted(paths, key=lambda path: path.stat().st_mtime, reverse=True)]


def snapshot(run_id: str) -> dict:
    '''将既有记录格式组合为展示数据，不替代任务验收结论。'''
    path = run_path(run_id)
    agent, safety = read_lines(path / 'agent.jsonl'), read_lines(path / 'safety.jsonl')
    states = read_lines(path / 'world.jsonl')
    submissions = read_lines(path / 'human_inputs.jsonl')
    goals = [item for item in submissions if item.get('kind', 'goal') == 'goal']
    round_start = datetime.fromisoformat(goals[-1]['recorded_at']).timestamp() if goals else 0
    responses = [r for r in agent if r.get('type') == 'llm_response'
                 and datetime.fromisoformat(r['recorded_at']).timestamp() >= round_start]
    llm = responses[-1] if responses else {}
    human = goals[-1]['text'] if goals else ((path / 'test_temp_human.txt').read_text() if (path / 'test_temp_human.txt').exists() else '')
    if not human:
        human = llm.get('prompt', '').partition('\nHumanInput: ')[2]
    actions = []
    for line in llm.get('response', '').splitlines():
        if line.strip().startswith('{'):
            try:
                action = json.loads(line)
                action['arguments'] = json.loads(action['input'])
                actions.append(action)
            except (json.JSONDecodeError, KeyError, TypeError):
                continue
    report_files = sorted((p for p in (path / 'behavior_results').glob('*.json')
                           if p.stat().st_mtime >= round_start), key=lambda p: p.stat().st_mtime)
    controls = [row['event'] for row in agent if row.get('type') == 'agent_control'
                and datetime.fromisoformat(row['recorded_at']).timestamp() >= round_start]
    if controls:
        goal_id = controls[-1]['goal_id']
        controls = [event for event in controls if event['goal_id'] == goal_id]
        human = controls[-1]['human_input']
        tasks = [event for event in controls if event['status'] == 'AWAITING_CONFIRMATION']
        task = tasks[-1] if tasks else {}
        actions = [{**action, 'arguments': json.loads(action['input'])} for action in task.get('actions', [])]
        returned = [event for event in controls if event['status'] == 'EXECUTION_RETURNED']
        reports = [event.get('execution_result') or {} for event in returned]
        report = next((event.get('execution_result') or {} for event in reversed(returned)
                       if event['task_id'] == task.get('task_id')), {})
    else:
        reports = [read_json(file, {}) for file in report_files]
        report = reports[-1] if reports else {}
    result_file = path / 'test_temp_result.json'
    result = read_json(result_file, {}) if result_file.exists() and result_file.stat().st_mtime >= round_start else {}
    correction = read_json(path / 'test_temp_input_scope_correction.json', {})
    video = next((p.name for p in (path / 'baylands_flight.mp4', path / 'bridge_capture_demo.mp4',
                                  path / 'm7_flight_demo.mp4') if p.exists()), None)
    poster = f'{run_id}/test_temp_preview.png' if (path / 'test_temp_preview.png').exists() else None
    goal_ended = bool(controls and controls[-1].get('goal_outcome')) or bool(not controls and report)
    photos = observation_photos(reports) if goal_ended else []
    last_detected = next((photo for photo in reversed(photos) if photo.get('target_detected') is True), None)
    if last_detected is not None:
        photos = [last_detected]
    marker = path / 'test_temp_recording_started_at.txt'
    origin = datetime.fromisoformat(marker.read_text()).timestamp() - 1 if marker.exists() else None
    recovery = read_json(path / 'test_temp_operator_recovery_response.json', {})
    return {'id': run_id, 'human': human, 'submissions': submissions, 'llm': llm, 'agent_events': agent,
        'operator_recovery': recovery.get('output', {}), 'dialogue': controls,
        'actions': actions, 'safety': safety, 'states': states[::max(1, len(states) // 500)],
        'last_state': states[-1] if states else None, 'report': report, 'result': result,
        'correction': correction, 'video': f'{run_id}/{video}' if video else None, 'video_origin': origin,
        'photos': photos, 'goal_ended': goal_ended, 'poster': poster, 'console': (path / 'agent_console.log').read_text()[-12000:] if (path / 'agent_console.log').exists() else ''}


def observation_photos(reports: list[dict]) -> list[dict]:
    '''按报告顺序交付照片，并把检测结论关联到对应的照片。'''
    photos = {}
    root = ARTIFACTS.resolve()
    for report in reports:
        for step in report.get('steps', []):
            name = step.get('name')
            if name not in {'capture_photo', 'inspect_target', 'inspect_image'}:
                continue
            try:
                output = json.loads(step.get('output', ''))
            except (ValueError, TypeError):
                continue
            if not isinstance(output, dict):
                continue
            rounds = output.get('rounds') if name == 'inspect_target' else None
            for observation in rounds if isinstance(rounds, list) and rounds else [output]:
                if not isinstance(observation, dict):
                    continue
                photo_id, filename = observation.get('photo_id'), observation.get('image_path')
                if not isinstance(photo_id, str) or not photo_id or not isinstance(filename, str):
                    continue
                image_path = Path(filename).resolve()
                if (not image_path.is_relative_to(root) or image_path.suffix.lower() not in IMAGE_SUFFIXES
                        or not image_path.is_file()):
                    continue
                relative_path = str(image_path.relative_to(root))
                photo = photos.setdefault(relative_path, {'path': relative_path, 'id': photo_id})
                if name == 'inspect_target':
                    result = observation.get('result')
                    if isinstance(result, dict):
                        photo['finding'] = result.get('finding')
                        photo['decision'] = result.get('decision')
                        photo['target_detected'] = {'FOUND': True, 'NOT_FOUND': False}.get(
                            photo['decision'], result.get('target_detected'))
                        if photo_id == output.get('photo_id') and output.get('stop_reason'):
                            photo['stop_reason'] = output['stop_reason']
                    else:
                        photo['inspection_incomplete'] = True
                elif name == 'inspect_image' and step.get('success'):
                    detection_cnt = observation.get('detection_cnt')
                    if type(detection_cnt) is int and detection_cnt >= 0:
                        photo.update(detection_cnt=detection_cnt, target_detected=detection_cnt > 0)
    return list(photos.values())


def frame_status(directory: Path | None, source: str) -> dict:
    '''只接受两路显示源，过期文件不能作为实时画面。'''
    if source not in {'gazebo', 'camera'}:
        raise ValueError('显示来源无效')
    state = read_json(directory / f'{source}.json', {}) if directory else {}
    updated = state.get('updated_at')
    valid = isinstance(updated, (int, float)) and -1 <= time.time() - updated <= 2
    path = directory / f'{source}.jpg' if directory else None
    available = bool(valid and path and path.is_file() and 0 < path.stat().st_size <= 1_000_000)
    return {'available': available, 'updated_at': updated if valid else None}


class Handler(BaseHTTPRequestHandler):
    '''提供只绑定本机的页面与有限接口。'''

    def do_GET(self) -> None:
        '''返回记录、实际状态或受限媒体。'''
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        try:
            if parsed.path == '/api/live-frames':
                directory = getattr(self.server, 'frames_dir', None)
                self.respond(200, {source: frame_status(directory, source) for source in ('gazebo', 'camera')})
            elif parsed.path == '/live-frame':
                source = query.get('source', [''])[0]
                directory = getattr(self.server, 'frames_dir', None)
                if frame_status(directory, source)['available']:
                    self.file(directory / f'{source}.jpg')
                else:
                    self.respond(503, {'error': '画面未连接或已过期'})
            elif parsed.path == '/api/status':
                self.respond(200, self.server.bridge.status())
            elif parsed.path == '/api/map':
                state = read_json(self.server.map_state, {}) if self.server.map_state else {}
                try:
                    validate_state(state)
                    error = None
                except (ValueError, KeyError, TypeError) as failure:
                    error = str(failure)
                self.respond(200, {'state': state, 'error': error, 'reference': getattr(self.server, 'map_reference', REFERENCE)})
            elif parsed.path == '/api/runs':
                self.respond(200, list_runs(self.server.bridge.run_dir))
            elif parsed.path == '/api/run':
                self.respond(200, snapshot(query.get('id', [''])[0]))
            elif parsed.path == '/media':
                path = (ARTIFACTS / query.get('path', [''])[0]).resolve()
                if not path.is_relative_to(ARTIFACTS.resolve()) or path.suffix.lower() not in IMAGE_SUFFIXES | {'.mp4', '.json', '.jsonl', '.txt'}:
                    raise ValueError('不允许读取该文件')
                self.file(path)
            elif parsed.path in {'/', '/app.js', '/style.css', '/map.html', '/map.js'}:
                self.file(STATIC / ('index.html' if parsed.path == '/' else parsed.path[1:]))
            else:
                self.respond(404, {'error': '接口不存在'})
        except (ValueError, FileNotFoundError) as error:
            self.respond(400, {'error': str(error)})

    def do_POST(self) -> None:
        '''在原入口就绪时接受原文；不提供任意命令执行接口。'''
        try:
            if self.headers.get('Origin') != f'http://{self.headers.get("Host")}' or self.headers.get('X-Flight-UI') != '1':
                raise ValueError('请求来源无效')
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 16000:
                raise ValueError('请求长度无效')
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise TypeError('请求必须为 JSON 对象')
            if self.path == '/api/connect':
                self.server.bridge.start()
            elif self.path == '/api/map-target':
                state = read_json(self.server.map_state, {}) if self.server.map_state else {}
                target = prepare_target(body, state)
                task = body.get('task', '')
                if not isinstance(task, str) or not task.strip() or len(task.encode()) > 6000:
                    raise ValueError('请先填写任务指令')
                text = (task + '\n用户确认的地图观察点：' + target['name']
                    + f'；WGS84 纬度 {target["latitude"]}，经度 {target["longitude"]}。'
                    + f'对应 goto 参数 north_m={target["north_m"]}, east_m={target["east_m"]}, '
                    + f'altitude_m={target["altitude_m"]}（相对 Home 高度），acceptance_radius_m=1.0。'
                    + '使用此观察点，不自行更改地点；按原指令执行视觉检查，交付照片和检测结果。')
                token = secrets.token_urlsafe(24)
                self.server.map_confirmation = {'token': token, 'target': target, 'text': text}
                self.respond(200, {'token': token, 'target': target, 'text': text})
                return
            elif self.path == '/api/input':
                if body.get('map_token'):
                    confirmed = self.server.map_confirmation
                    if not confirmed or body['map_token'] != confirmed['token']:
                        raise ValueError('地图标记已变更，请重新确认')
                    state = read_json(self.server.map_state, {})
                    validate_state(state)
                    if reference_key(state) != confirmed['target']['reference_key']:
                        raise ValueError('PX4 局部参考已重置，请重新确认地图标记')
                    if body.get('text') != confirmed.get('text'):
                        raise ValueError('确认后的任务已改动，请重新确认地图标记')
                self.server.bridge.send(body)
                self.server.map_confirmation = None
            else:
                raise ValueError('接口不存在')
            self.respond(200, self.server.bridge.status())
        except (ValueError, TypeError, OSError, KeyError) as error:
            self.respond(409, {'error': str(error)})

    def respond(self, status: int, value: object) -> None:
        '''发送不缓存的 UTF-8 JSON。'''
        data = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def file(self, path: Path) -> None:
        '''支持视频字节范围请求，逐块传输而不整体载入内存。'''
        size = path.stat().st_size
        start, end = 0, size - 1
        partial = self.headers.get('Range', '').startswith('bytes=')
        if partial:
            first, last = self.headers['Range'][6:].split('-', 1)
            if not first:
                start = max(0, size - int(last))
            else:
                start, end = int(first), min(int(last) if last else end, end)
            if not 0 <= start <= end:
                self.send_error(416)
                return
        self.send_response(206 if partial else 200)
        self.send_header('Content-Type', mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
        self.send_header('Content-Length', str(end - start + 1))
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Cache-Control', 'no-store')
        if partial:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.end_headers()
        try:
            with path.open('rb') as stream:
                stream.seek(start)
                remaining = end - start + 1
                while remaining:
                    chunk = stream.read(min(65536, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass


def main() -> None:
    '''创建本地 HTTP 服务；仅显式传入 live-dir 时允许连接真实入口。'''
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--live-dir', type=Path)
    parser.add_argument('--map-state', type=Path)
    parser.add_argument('--frames-dir', type=Path)
    parser.add_argument('--map-reference', choices=('baylands', 'purdue'), default='baylands')
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.bridge = AgentBridge(ROOT, args.live_dir.resolve() if args.live_dir else None)
    server.map_state = args.map_state.resolve() if args.map_state else None
    server.map_confirmation = None
    server.frames_dir = args.frames_dir.resolve() if args.frames_dir else None
    server.map_reference = read_json(ROOT / 'configs' / args.map_reference / 'resources.json', {})['reference']
    print(f'http://127.0.0.1:{args.port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.bridge.close()
        server.server_close()


if __name__ == '__main__':
    main()
