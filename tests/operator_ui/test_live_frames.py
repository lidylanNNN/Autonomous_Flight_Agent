'''验证正式 HTTP 的显示源、过期拒绝及快照文件有界性。'''
import json
import sys
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'operator_ui'))
import server
from live_frames import write_frame


def test_temp_live_frame_http(tmp_path: Path) -> None:
    '''实际路由读新帧、拒绝旧帧和未知来源，缺一路不影响另一路。'''
    test_temp_http = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    test_temp_http.frames_dir = tmp_path
    test_temp_http.map_state = None
    test_temp_http.map_reference = {"latitude_deg": 40.427751, "longitude_deg": -86.912004}
    test_temp_thread = Thread(target=test_temp_http.serve_forever, daemon=True)
    test_temp_thread.start()
    test_temp_origin = f'http://127.0.0.1:{test_temp_http.server_address[1]}'
    test_input_jpeg = b'\xff\xd8test_temp_jpeg\xff\xd9'
    try:
        with urlopen(test_temp_origin + '/api/map') as test_temp_response:
            test_temp_map = json.load(test_temp_response)
        assert test_temp_map['reference'] == test_temp_http.map_reference
        assert test_temp_map['error'] is not None  # 未提供位置状态，不能启用地图点选派发。
        write_frame(tmp_path, 'camera', test_input_jpeg)
        with urlopen(test_temp_origin + '/api/live-frames') as test_temp_response:
            test_temp_state = json.load(test_temp_response)
        assert test_temp_state['camera']['available']
        assert not test_temp_state['gazebo']['available']
        with urlopen(test_temp_origin + '/live-frame?source=camera') as test_temp_response:
            assert test_temp_response.read() == test_input_jpeg
            assert test_temp_response.headers['Cache-Control'] == 'no-store'
        (tmp_path / 'camera.json').write_text(json.dumps({'updated_at': time.time() - 3}))
        for test_input_source, expected_output_status in [('camera', 503), ('../outside', 400)]:
            with pytest.raises(HTTPError) as test_temp_failure:
                urlopen(test_temp_origin + '/live-frame?source=' + test_input_source)
            assert test_temp_failure.value.code == expected_output_status
        write_frame(tmp_path, 'camera', test_input_jpeg)
        write_frame(tmp_path, 'gazebo', test_input_jpeg)
        assert {test_temp_path.name for test_temp_path in tmp_path.iterdir()} == {
            'camera.jpg', 'camera.json', 'gazebo.jpg', 'gazebo.json'}
        with pytest.raises(ValueError):
            write_frame(tmp_path, 'camera', b'0' * 1_000_001)
    finally:
        test_temp_http.shutdown()
        test_temp_http.server_close()
        test_temp_thread.join(timeout=3)
