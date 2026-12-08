'''检查模型业务记录与完整审计报告分开，早期坐标和失败信息不会被删。'''
from copy import deepcopy
import json

import pytest

from agent.components.planning_history import history_for_planning


def test_temp_history(test_input_name: str, test_input_output: object) -> list[dict]:
    '''构造单次真实类型报告，动作内容不是实际执行证据。'''
    return [{'role': 'tool', 'kind': 'execution_result', 'task_id': 'test_temp_task',
        'content': {'success': False, 'steps': [{'name': test_input_name, 'success': False,
            'output': json.dumps(test_input_output, ensure_ascii=False), 'error': None}]}}]


test_temp_history.__test__ = False

def test_temp_map_preserves_all_candidates() -> None:
    '''移除审计信息仍保留全部候选和精确坐标，且不修改原始报告。'''
    test_input_candidate = {'place_id': 'osm:way:1', 'name': '测试楼', 'matched_names': ['测试楼'],
        'latitude_deg': 40.425270258333335, 'longitude_deg': -86.91519288333332,
        'roof_geometry': None, 'building_height_m': None, 'source_url': 'test_temp_url',
        'osm_version': 7, 'test_temp_future_business_field': '保留未知业务字段'}
    test_input_history = test_temp_history('resolve_poi', {'source': 'resolve_poi_server',
        'status': 'AMBIGUOUS', 'candidates': [test_input_candidate, test_input_candidate | {'place_id': 'osm:way:2'}],
        'candidate_cnt': 2, 'error_code': None, 'catalog_sha256': 'test_temp_hash',
        'attribution': 'test_temp_attribution', 'license_url': 'test_temp_license'})
    expected_output_original = deepcopy(test_input_history)
    history = history_for_planning(test_input_history)
    output = history[0]['content']['steps'][0]['output']
    assert test_input_history == expected_output_original
    assert history[0]['content']['success'] is False and output['status'] == 'AMBIGUOUS'
    assert output['candidate_cnt'] == 2 and len(output['candidates']) == 2
    assert output['candidates'][0] == {k: v for k, v in test_input_candidate.items() if k not in {'source_url', 'osm_version'}}
    assert 'catalog_sha256' not in output and 'attribution' not in output


@pytest.mark.parametrize('test_input_name', ['takeoff', 'goto', 'hold', 'rtl', 'land'])
def test_temp_flight_failures_and_navigation_remain(test_input_name: str) -> None:
    '''审批 ID 不进模型，但错误、导航目标和未独立验证的含义都保留。'''
    test_input_output = {'source': 'flight_atomic_action_server', 'proposal_id': 'test_temp_p',
        'decision_id': 'test_temp_d', 'execution_id': 'test_temp_e',
        'execution_status': 'FAILED', 'reason_codes': ['test_temp_reason'],
        'failure_code': 'LOCAL_REFERENCE_CHANGED', 'error_code': 'test_temp_error',
        'verification': 'INCONCLUSIVE', 'navigation': {'requested_target': {'latitude_deg': 40},
            'local_target': {'north_m': -35, 'east_m': -80}, 'reference': {'latitude_deg': 41},
            'state_id': 'test_temp_state'}}
    history = history_for_planning(test_temp_history(test_input_name, test_input_output))
    output = history[0]['content']['steps'][0]['output']
    assert output['failure_code'] == 'LOCAL_REFERENCE_CHANGED' and output['execution_status'] == 'FAILED'
    assert output['reason_codes'] == ['test_temp_reason'] and output['error_code'] == 'test_temp_error'
    assert output['verification'] == 'INCONCLUSIVE'
    assert output['navigation'] == {'requested_target': {'latitude_deg': 40}, 'local_target': {'north_m': -35, 'east_m': -80}}
    assert not {'proposal_id', 'decision_id', 'execution_id'} & output.keys()


@pytest.mark.parametrize('test_input_name', ['capture_photo', 'inspect_image'])
def test_temp_photo_audit_fields_stay_out_of_planning(test_input_name: str) -> None:
    '''保留完整检测结果，照片 ID、路径和哈希只留在原始报告。'''
    test_input_output = {'source': test_input_name + '_server', 'photo_id': 'test_temp_photo',
        'image_path': '/test_temp_image', 'metadata_path': '/test_temp_metadata', 'sha256': 'test_temp_hash',
        'detections': [{'class': 'person', 'xywh': [1, 2, 3, 4], 'svm_score': .3}],
        'detection_cnt': 1, 'error_code': None, 'message': 'test_temp_message'}
    test_input_history = test_temp_history(test_input_name, test_input_output)
    history = history_for_planning(test_input_history)
    assert json.loads(test_input_history[0]["content"]["steps"][0]["output"]) == test_input_output
    output = history[0]['content']['steps'][0]['output']
    assert output['detections'] == test_input_output['detections'] and output['detection_cnt'] == 1
    assert output['message'] == 'test_temp_message' and 'error_code' not in output
    assert not {'photo_id', 'image_path', 'metadata_path', 'sha256'} & output.keys()


@pytest.mark.parametrize('test_input_output', ['test_temp_bad_json', '[]', '{"source":"test_temp_unknown"}',
    '{"source":"resolve_poi_server","candidates":[null]}', '{"source":"resolve_poi_server","value":NaN}'])
def test_temp_unknown_or_invalid_output_kept(test_input_output: str) -> None:
    '''未知或异常结果不伪装为成功摘要，不擅自删除其内容。'''
    test_input_history = test_temp_history('resolve_poi', {})
    test_input_history[0]['content']['steps'][0]['output'] = test_input_output
    assert history_for_planning(test_input_history) == test_input_history


def test_temp_success_report_has_one_status_and_native_output() -> None:
    '''成功只表达一次，output 是对象，未知几何字段的 null 不受空错误整理影响。'''
    test_input_history = test_temp_history('goto', {'source': 'flight_atomic_action_server',
        'execution_status': 'SUCCEEDED', 'error_code': None, 'failure_code': None,
        'reason_codes': ['CHECKS_PASSED'], 'verification': 'INCONCLUSIVE',
        'navigation': {'requested_target': {'latitude_deg': 40, 'altitude_m': 30, 'acceptance_radius_m': 5},
            'local_target': {'north_m': -35, 'east_m': -80, 'altitude_m': 30, 'acceptance_radius_m': 5}}})
    report = test_input_history[0]['content']
    report.update(success=True, schema_version=1, info=0, summary='successfully executed behavior')
    report['steps'][0].update(success=True, index=1)
    content = history_for_planning(test_input_history)[0]['content']
    assert set(content) == {'success', 'steps'}
    assert set(content['steps'][0]) == {'name', 'output'}
    output = content['steps'][0]['output']
    assert output == {'verification': 'INCONCLUSIVE', 'navigation': {
        'requested_target': {'latitude_deg': 40}, 'local_target': {'north_m': -35, 'east_m': -80,
            'altitude_m': 30, 'acceptance_radius_m': 5}}}
    assert isinstance(report['steps'][0]['output'], str)


def test_temp_partial_failure_keeps_step_outcomes_and_diagnostics() -> None:
    '''混合成功与失败仍逐步可辨，不删除失败说明、非零标志和工具异常。'''
    test_input_history = test_temp_history('capture_photo', {'source': 'capture_photo_server', 'photo_id': 'test_temp_photo'})
    report = test_input_history[0]['content']
    report.update(info=2, summary='test_temp_failed_second_step')
    report['steps'][0]['success'] = True
    report['steps'].append({'name': 'inspect_image', 'success': False, 'error': 'test_temp_transport_error',
        'output': json.dumps({'source': 'inspect_image_server', 'photo_id': 'test_temp_photo',
            'error_code': 'SERVICE_ERROR', 'message': 'test_temp_error_detail'})})
    content = history_for_planning(test_input_history)[0]['content']
    assert not content['success'] and content['info'] == 2 and content['summary'] == 'test_temp_failed_second_step'
    assert [s['success'] for s in content['steps']] == [True, False]
    assert content['steps'][1]['error'] == 'test_temp_transport_error'
    assert content['steps'][1]['output']['error_code'] == 'SERVICE_ERROR'
    assert content['steps'][1]['output']['message'] == 'test_temp_error_detail'


def test_temp_navigation_mismatch_is_not_hidden() -> None:
    '''导航转换前后若高度不一致，两处都保留，不能靠精简掩盖参数错误。'''
    test_input_history = test_temp_history('goto', {'source': 'flight_atomic_action_server',
        'navigation': {'requested_target': {'altitude_m': 30}, 'local_target': {'altitude_m': 20}}})
    output = history_for_planning(test_input_history)[0]['content']['steps'][0]['output']
    assert output['navigation'] == {'requested_target': {'altitude_m': 30}, 'local_target': {'altitude_m': 20}}


def test_temp_detector_keeps_name_and_results_without_runtime_configuration() -> None:
    '''检测器身份和完整检测结果保留，运行参数和系数哈希仅留审计原文。'''
    test_input_tool = {'name': 'test_temp_detector', 'opencv_version': 'test_temp_version',
        'coefficients_sha256': 'test_temp_hash', 'parameters': {'scale': 1.05}, 'device': 'CPU',
        'opencv_thread_cnt': 1, 'test_temp_future_business_field': '保留'}
    test_input_history = test_temp_history('inspect_image', {'source': 'inspect_image_server',
        'tool': test_input_tool, 'detections': [], 'detection_cnt': 0})
    output = history_for_planning(test_input_history)[0]['content']['steps'][0]['output']
    assert output['tool'] == {'name': 'test_temp_detector', 'test_temp_future_business_field': '保留'}
    assert output['detections'] == [] and output['detection_cnt'] == 0
