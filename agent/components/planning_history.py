'''为模型保留工具业务结果；完整审计数据继续由原历史和 Trace 保存。'''
from copy import deepcopy
import json
from typing import Any

_SOURCES = {'inspect_target': 'inspect_target_server', 'resolve_poi': 'resolve_poi_server', 'capture_photo': 'capture_photo_server',
            'inspect_image': 'inspect_image_server',
            **{name: 'flight_atomic_action_server' for name in ('takeoff', 'goto', 'hold', 'rtl', 'land')}}
_SUCCESS_MESSAGES = {'capture_photo': {'照片和来源信息已保存'},
                     'inspect_image': {'检测完成', '该图片未检出人物'}}


def history_for_planning(history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    '''在副本中整理已知工具报告，未知步骤与原始历史不变。'''
    result = deepcopy(history)
    for entry in result:
        if entry.get('role') != 'tool' or entry.get('kind') != 'execution_result':
            continue
        report = entry.get('content')
        if not isinstance(report, dict) or not isinstance(report.get('steps'), list):
            continue
        changed = False
        for step in report['steps']:
            if not isinstance(step, dict):
                continue
            output = _business_output(step.get('name'), step.get('output'), step.get('success'))
            if output is None:
                continue
            changed = True
            step['output'] = output
            step.pop('index', None)
            if step.get('error') is None:
                step.pop('error', None)
            if report.get('success') is True and step.get('success') is True:
                step.pop('success')
        if changed:
            for key, value in (('schema_version', 1), ('info', 0)):
                if report.get(key) == value:
                    report.pop(key)
            if report.get('success') is True and report.get('summary') == 'successfully executed behavior':
                report.pop('summary')
    return result


def _business_output(name: str | None, raw: Any, success: bool | None) -> dict[str, Any] | None:
    '''返回已知工具的直接业务对象；无法安全解析时保留原始步骤。'''
    if not isinstance(name, str) or name not in _SOURCES or not isinstance(raw, str):
        return None
    try:
        output = json.loads(raw)
        if not isinstance(output, dict) or output.get('source') != _SOURCES[name]:
            return None
        json.dumps(output, allow_nan=False)  # 校验未知字段中的非有限数，不将异常伪装为摘要。
        if name == 'resolve_poi':
            for key in ('catalog_sha256', 'attribution', 'license_url'):
                output.pop(key, None)
            for candidate in output.get('candidates', []):
                for key in ('osm_version', 'source_url'):
                    candidate.pop(key, None)
        elif name == 'inspect_target':
            for key in ('photo_id', 'image_path', 'model_info', 'acquisition', 'rounds'):
                output.pop(key, None)
            if output.get('stop_reason') != 'MOVE_POSITION':
                output.pop('scan_id', None)
        elif name in ('capture_photo', 'inspect_image'):
            for key in ('photo_id', 'image_path', 'metadata_path', 'sha256'):
                output.pop(key, None)
            tool = output.get('tool')
            if isinstance(tool, dict):
                for key in ('opencv_version', 'coefficients_sha256', 'device', 'opencv_thread_cnt', 'parameters'):
                    tool.pop(key, None)
            if success is True and output.get('message') in _SUCCESS_MESSAGES.get(name, set()):
                output.pop('message')
        else:
            for key in ('proposal_id', 'decision_id', 'execution_id'):
                output.pop(key, None)
            if success is True and not output.get('error_code') and not output.get('failure_code'):
                if output.get('execution_status') == 'SUCCEEDED':
                    output.pop('execution_status')
                if output.get('reason_codes') == ['CHECKS_PASSED']:
                    output.pop('reason_codes')
            navigation = output.get('navigation')
            if isinstance(navigation, dict):
                for key in ('reference', 'state_id'):
                    navigation.pop(key, None)
                requested, local = navigation.get('requested_target'), navigation.get('local_target')
                if isinstance(requested, dict) and isinstance(local, dict):
                    for key in ('altitude_m', 'acceptance_radius_m'):
                        if key in local and requested.get(key) == local[key]:
                            requested.pop(key, None)
        output.pop('source')
        if output.get('schema_version') == 1:
            output.pop('schema_version')
        for key in ('error_code', 'failure_code'):
            if output.get(key) is None:
                output.pop(key, None)
        return output
    except (ValueError, TypeError, AttributeError):
        return None
