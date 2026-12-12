'''检查命令入口发出的媒体请求和返回契约。'''
import base64
import json
import sys
from contextlib import contextmanager
from unittest.mock import MagicMock

import pytest

from agent.components import llm_provider
from perception.entrypoints.inspect_target import main


@pytest.mark.parametrize(('test_input_yaw', 'expected_output_code'), [(10, 0), (31, 1)])
def test_temp_inspect_target_requests_photo_and_checks_angle(
    tmp_path, monkeypatch, capsys, test_input_yaw, expected_output_code,
):
    '''使用 HTTP 替身验证图像、预算接线和超出建议范围的返回值。'''
    test_input_image = b'\x89PNG\r\n\x1a\n' + b'test_temp_pixels'
    test_input_path = tmp_path / 'test_temp_image.png'
    test_input_path.write_bytes(test_input_image)
    monkeypatch.setattr(sys, 'argv', [
        'inspect_target', '--image', str(test_input_path), '--target', '设备柜', '--check', '门是否关好',
    ])
    monkeypatch.setenv('FLIGHT_LLM_API_KEY', 'test_temp_key')
    monkeypatch.setenv('FLIGHT_LLM_MODEL', 'deepseek-flash')
    monkeypatch.setenv('FLIGHT_LLM_BASE_URL', 'https://api.deepseek.com')
    test_temp_reserved_prompts = []

    @contextmanager
    def test_temp_budget(prompt, info):
        '''记录进预算检查的是文本。'''
        test_temp_reserved_prompts.append(prompt)
        yield

    monkeypatch.setattr(llm_provider, 'reserve_budget', test_temp_budget)
    test_temp_opener = MagicMock()
    monkeypatch.setattr(llm_provider.urllib.request, 'build_opener', lambda _: test_temp_opener)
    test_temp_response = test_temp_opener.open.return_value.__enter__.return_value
    test_temp_response.status = 200
    test_temp_response.read.return_value = json.dumps({
        'model': 'deepseek-flash',
        'usage': {'prompt_tokens': 700, 'completion_tokens': 50, 'total_tokens': 750,
                  'prompt_cache_hit_tokens': 0, 'prompt_cache_miss_tokens': 700},
        'choices': [{'finish_reason': 'stop', 'message': {'role': 'assistant', 'content': json.dumps({
            'decision': 'TURN_CAMERA', 'finding': '门框右侧出画', 'evidence': ['柜门部分可见'],
            'unverified_regions': ['右门框'], 'yaw_delta_deg': test_input_yaw, 'pitch_delta_deg': 0,
        })}}],
    }).encode()

    assert main() == expected_output_code
    test_temp_content = json.loads(test_temp_opener.open.call_args.args[0].data)['messages'][0]['content']
    assert test_temp_content[0]['text'] == test_temp_reserved_prompts[0]
    assert '设备柜' in test_temp_reserved_prompts[0] and 'base64' not in test_temp_reserved_prompts[0]
    assert base64.b64decode(test_temp_content[1]['image_url']['url'].split(',', 1)[1]) == test_input_image
    test_temp_output = capsys.readouterr()
    if expected_output_code == 0:
        assert json.loads(test_temp_output.out)['result']['yaw_delta_deg'] == 10
    else:
        assert json.loads(test_temp_output.err) == {'error': 'INSPECTION_INVALID_RESPONSE'}


def test_temp_capture_failure_prevents_model_request(tmp_path, monkeypatch, capsys):
    '''仿真采集失败时不上传图片，也不读取旧帧。'''
    from types import SimpleNamespace
    from unittest.mock import Mock

    import perception.entrypoints.inspect_target as entrypoint

    monkeypatch.setattr(sys, 'argv', [
        'inspect_target', '--initial-pitch-deg=-45', '--capture-dir', str(tmp_path),
        '--target', '设备柜', '--check', '门是否关好',
    ])
    (tmp_path / 'camera.png').write_bytes(b'\x89PNG\r\n\x1a\nold')
    monkeypatch.setattr(entrypoint.subprocess, 'run', lambda *args, **kwargs: SimpleNamespace(returncode=1))
    test_temp_model = Mock()
    monkeypatch.setattr(entrypoint, '_request_completion', test_temp_model)
    assert entrypoint.main() == 1
    test_temp_model.assert_not_called()
    assert json.loads(capsys.readouterr().err) == {'error': 'INSPECTION_GIMBAL_CAPTURE_FAILED'}


@pytest.mark.parametrize('test_input_second_result', ['FOUND', 'MOVE_POSITION', 'TURN_CAMERA', 'GIMBAL_LIMIT', None])
def test_inspect_target_service_records_result(tmp_path, monkeypatch, test_input_second_result):
    from perception.entrypoints import inspect_target_service as service
    from perception.entrypoints.inspect_target import TargetInspection

    test_temp_photos = tmp_path / 'photos'
    test_temp_photos.mkdir()
    test_temp_node = MagicMock()
    test_temp_node_factory = MagicMock(return_value=test_temp_node)
    monkeypatch.setattr(service, 'Node', test_temp_node_factory)
    monkeypatch.setattr(service.rclpy, 'init', MagicMock())
    monkeypatch.setattr(service.rclpy, 'try_shutdown', MagicMock())
    monkeypatch.setenv('FLIGHT_PURDUE_GIMBAL_TASK', '1')
    monkeypatch.setenv('GZ_PARTITION', 'afa_purdue_views')
    monkeypatch.setattr(sys, 'argv', ['inspect_target_service', '--photo-root', str(test_temp_photos)])
    def test_temp_save_image(pitch_deg, folder, *, yaw_deg):
        if test_input_second_result is None and yaw_deg != 0:
            raise OSError('capture failed')
        folder.mkdir()
        image = folder / 'camera.png'
        image.write_bytes(folder.name.encode())
        return image, {'measured_pitch_deg': pitch_deg + 0.75, 'measured_yaw_deg': yaw_deg + 0.5}

    test_temp_capture = MagicMock(side_effect=test_temp_save_image)
    monkeypatch.setattr(service, '_capture_simulation_view', test_temp_capture)
    test_input_turn = TargetInspection(
        decision='TURN_CAMERA', finding='partially visible', evidence=['roof'], unverified_regions=[],
        yaw_delta_deg=20, pitch_delta_deg=10,
    )
    test_input_found = TargetInspection(
        decision='FOUND', finding='person visible', evidence=['person'], unverified_regions=[],
        yaw_delta_deg=None, pitch_delta_deg=None,
    )
    test_input_move = TargetInspection(
        decision='MOVE_POSITION', finding='roof edge occluded', evidence=[], unverified_regions=['roof edge'],
        yaw_delta_deg=None, pitch_delta_deg=None,
    )
    test_input_not_found = TargetInspection(
        decision='NOT_FOUND', finding='roof fully checked', evidence=['roof edge and roof center covered'],
        unverified_regions=[], yaw_delta_deg=None, pitch_delta_deg=None,
    )
    if test_input_second_result == 'FOUND':
        test_temp_results = [test_input_turn, test_input_found]
    elif test_input_second_result == 'MOVE_POSITION':
        test_temp_results = [test_input_turn, test_input_move, test_input_not_found]
    elif test_input_second_result == 'GIMBAL_LIMIT':
        test_temp_results = [test_input_turn.model_copy(update={'yaw_delta_deg': 0})]
    else:
        test_temp_results = [test_input_turn] + [test_input_turn.model_copy(
            update={'yaw_delta_deg': 1, 'pitch_delta_deg': 1},
        )] * 7
    test_temp_model = MagicMock(side_effect=test_temp_results)
    monkeypatch.setattr(service, 'inspect_target', test_temp_model)
    test_temp_responses = []

    def test_temp_spin(_node):
        test_temp_callback = test_temp_node.create_service.call_args.args[2]
        test_input_request = service.AtomicAction.Request(
            input='{"target":"University Hall 楼顶入口","target_relative_direction":"右前下方",'
                  '"check":"people","initial_pitch_deg":'
                  + ('0}' if test_input_second_result == 'GIMBAL_LIMIT' else '-60}'),
        )
        test_temp_responses.append(test_temp_callback(test_input_request, service.AtomicAction.Response()))
        if test_input_second_result == 'MOVE_POSITION':
            output = json.loads(test_temp_responses[0].output)
            test_input_resume = json.loads(test_input_request.input)
            test_input_resume.update(scan_id=output['scan_id'], target_relative_direction='正下方')
            test_temp_responses.append(test_temp_callback(
                service.AtomicAction.Request(input=json.dumps(test_input_resume)),
                service.AtomicAction.Response(),
            ))

    monkeypatch.setattr(service.rclpy, 'spin', test_temp_spin)
    service.main()
    test_temp_records = (tmp_path / 'inspect_target.jsonl').read_text().splitlines()
    test_temp_record = json.loads(test_temp_records[0])
    assert test_temp_record['type'] == 'target_inspection'
    test_temp_event = test_temp_record['event']
    if test_input_second_result == 'GIMBAL_LIMIT':
        output = json.loads(test_temp_responses[0].output)
        assert output['stop_reason'] == 'MOVE_POSITION'
        assert output['result']['decision'] == 'MOVE_POSITION'
        assert output['move_reason'] == 'GIMBAL_LIMIT_REACHED'
        assert output['remaining_capture_cnt'] == 7
        assert test_temp_capture.call_count == 1
        return
    assert test_temp_event['request']['initial_pitch_deg'] == -60
    output = test_temp_event['output']
    assert output == json.loads(test_temp_responses[0].output)
    assert test_temp_event['success'] == (test_input_second_result is not None)
    first, second = output['rounds'][:2]
    assert test_temp_event['request']['target_relative_direction'] == '右前下方'
    assert test_temp_model.call_args_list[0].kwargs['target_relative_direction'] == '右前下方'
    assert first['photo_id'] == test_temp_event['inspection_id']
    assert first['result']['pitch_delta_deg'] == 10
    assert second['requested_pitch_deg'] == -49.25
    assert second['requested_yaw_deg'] == 20.5
    assert (test_temp_photos / first['photo_id'] / 'camera.png').is_file()
    if test_input_second_result == 'MOVE_POSITION':
        assert output['stop_reason'] == 'MOVE_POSITION'
        assert output['remaining_capture_cnt'] == 6
        test_temp_resumed = json.loads(test_temp_responses[1].output)
        assert test_temp_resumed['scan_id'] == output['scan_id']
        assert test_temp_resumed['stop_reason'] == 'NOT_FOUND'
        assert test_temp_resumed['remaining_capture_cnt'] == 5
        assert [item['round_index'] for item in test_temp_resumed['rounds']] == [3]
        assert test_temp_model.call_args.kwargs['earlier_observations'][-1]['unverified_regions'] == ['roof edge']
    elif test_input_second_result is not None:
        expected_output_capture_cnt = 2 if test_input_second_result == 'FOUND' else 8
        assert test_temp_model.call_count == len(output['rounds']) == expected_output_capture_cnt
        photo_ids = [item['photo_id'] for item in output['rounds']]
        assert len(set(photo_ids)) == expected_output_capture_cnt
        assert photo_ids[-1] == output['photo_id']
        assert test_temp_model.call_args.args[2] == photo_ids[-1].encode()
        assert all((test_temp_photos / photo_id / 'camera.png').is_file() for photo_id in photo_ids)
        assert test_temp_event['failed_stage'] is None
        expected_output_stop = 'FOUND' if test_input_second_result == 'FOUND' else 'CAPTURE_LIMIT_REACHED'
        assert output['stop_reason'] == expected_output_stop
        assert output['result']['decision'] == test_input_second_result
    else:
        assert test_temp_event['failed_stage'] == 'capture'
        assert 'photo_id' not in second
        assert test_temp_model.call_count == 1
