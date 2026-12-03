'''直接检查统一模型格式，覆盖旧格式和会造成误派发的歧义。'''
import json

import pytest

from agent.components.behavior_parser import extract_decision


@pytest.mark.parametrize('test_input_fault', [
    'legacy', 'duplicate', 'version', 'extra', 'unknown_control', 'empty_actions',
    'terminal_actions', 'empty_message', 'too_many', 'duplicate_input', 'non_object_input',
    'multiple_blocks', 'array', 'nan',
])
def test_temp_reject_invalid_decision(test_input_fault: str) -> None:
    '''非法字段、控制和参数在主循环展示确认前被拒绝。'''
    test_input_value = {'schema_version': 1, 'control': 'CONTINUE', 'message': 'test_temp_reason',
                        'actions': [{'name': 'resolve_poi', 'input': '{"query":"test_temp_name"}'}]}
    if test_input_fault == 'version': test_input_value['schema_version'] = True
    if test_input_fault == 'extra': test_input_value['extra'] = 1
    if test_input_fault == 'unknown_control': test_input_value['control'] = 'test_temp_bad'
    if test_input_fault == 'empty_actions': test_input_value['actions'] = []
    if test_input_fault == 'terminal_actions': test_input_value['control'] = 'FINISH'
    if test_input_fault == 'empty_message': test_input_value['message'] = ' '
    if test_input_fault == 'too_many': test_input_value['actions'] *= 17
    if test_input_fault == 'duplicate_input': test_input_value['actions'][0]['input'] = '{"query":"a","query":"b"}'
    if test_input_fault == 'non_object_input': test_input_value['actions'][0]['input'] = '[]'
    if test_input_fault == 'nan': test_input_value['actions'][0]['input'] = '{"query":NaN}'
    test_input_text = json.dumps(test_input_value)
    if test_input_fault == 'legacy': test_input_text = '{"name":"resolve_poi","input":"{}"}'
    if test_input_fault == 'duplicate': test_input_text = test_input_text.replace('"schema_version": 1', '"schema_version":1,"schema_version":1')
    if test_input_fault == 'array': test_input_text = '['+test_input_text+']'
    test_input_text = '```json\n'+test_input_text+'\n```'
    if test_input_fault == 'multiple_blocks': test_input_text += '\n'+test_input_text
    with pytest.raises(ValueError, match='INVALID_BEHAVIOR_RESPONSE'):
        extract_decision(test_input_text)
