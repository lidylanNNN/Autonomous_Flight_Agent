'''主循环按目标规划；每轮整组确认后执行，成功或地点查询需要澄清时再次请求模型。'''
import json
from collections.abc import Callable
from copy import deepcopy
from typing import Any
from uuid import uuid4

from agent.components.behavior_parser import ENABLED_ACTIONS

DEFAULT_MAX_DECISIONS = 12


def run_session(env: Any, agent: Any, input_reader: Callable[[str], str], *,
                is_running: Callable[[], bool], logger: Any,
                record: Callable[[dict[str, Any]], None], max_decisions: int = DEFAULT_MAX_DECISIONS) -> None:
    '''串行处理目标，确认与步骤报告由主循环记录；记录失败直接停止会话。'''
    if type(max_decisions) is not int or not 1 <= max_decisions <= DEFAULT_MAX_DECISIONS:
        raise ValueError('INVALID_MAX_DECISIONS')
    while is_running():
        try:
            obs = env.get_obs()
            human = input_reader('目标> ')
            if not human.strip():
                continue
            _run_goal(human, obs, env, agent, input_reader, is_running, logger, record, max_decisions)
        except (EOFError, KeyboardInterrupt):
            return


def _run_goal(human: str, obs: Any, env: Any, agent: Any,
              read_input: Callable[[str], str], is_running: Callable[[], bool], logger: Any,
              record: Callable[[dict[str, Any]], None], max_decisions: int) -> None:
    '''累计保留当前目标的模型、用户和工具历史；正常结束由模型 FINISH 决定。'''
    goal_id, task_id = uuid4().hex, None
    decision_cnt = 0
    goal_history: list[dict[str, Any]] = []

    def event(status: str, **details: Any) -> None:
        '''记录当前目标和轮次；写失败时不能继续派发。'''
        if status in {'MODEL_FINISHED', 'MODEL_FAILED', 'USER_CANCELLED', 'USER_REJECTED',
                      'SESSION_STOPPED', 'GOAL_FAILED', 'DECISION_LIMIT_REACHED'}:
            details['goal_outcome'] = 'MODEL_COMPLETED' if status == 'MODEL_FINISHED' else 'ABORTED'
        record({'goal_id': goal_id, 'task_id': task_id, 'decision_cnt': decision_cnt,
                'human_input': human, 'status': status, **details})
        logger.info(f'{status} goal_id={goal_id} task_id={task_id}')

    event('GOAL_STARTED')
    try:
        while is_running() and decision_cnt < max_decisions:
            if not obs.success:
                raise RuntimeError('OBSERVATION_UNAVAILABLE')
            decision_cnt += 1
            task_id = None
            result = agent.get_action(human, obs, goal_history=deepcopy(goal_history))
            if not result.success:
                raise RuntimeError(f'DECISION_FAILED: {result.info}')
            decision = agent.extract_decision(result)
            event('DECISION_RECEIVED', control=decision.control, message=decision.message,
                  actions=decision.actions)
            model_turn = {'role': 'assistant', 'kind': 'decision', 'content': result.response}
            goal_history.append(model_turn)
            logger.info(decision.message)
            if decision.control == 'DESCRIBE_TOOLS':
                names = decision.described_tool_names()
                goal_history.append({'role': 'tool', 'kind': 'tool_descriptions', 'content': names})
                event('TOOL_DESCRIPTIONS_REQUESTED', names=names)
                continue
            if decision.control == 'WAIT_USER':
                if decision_cnt == max_decisions:
                    event('DECISION_LIMIT_REACHED')
                    return
                question_id = uuid4().hex
                model_turn['question_id'] = question_id
                event('WAITING_FOR_ANSWER', question_id=question_id, question=decision.message)
                logger.info(f'模型提问：{decision.message}')
                while is_running():
                    reply = read_input(f'回答 {question_id} <内容> / 取消 {question_id}> ')
                    if reply.strip() == f'取消 {question_id}':
                        event('USER_CANCELLED', question_id=question_id)
                        return
                    prefix = f'回答 {question_id} '
                    if reply.startswith(prefix) and reply[len(prefix):].strip():
                        user_answer = reply[len(prefix):]
                        goal_history.append({'role': 'user', 'kind': 'answer',
                                             'question_id': question_id, 'content': user_answer})
                        event('ANSWER_RECEIVED', question_id=question_id,
                              question=decision.message, answer=user_answer)
                        break
                    logger.warning('未收到有效回答：请使用当前问题编号回答或取消。')
                if not is_running():
                    event('SESSION_STOPPED')
                    return
                obs = env.get_obs()
                continue
            if decision.control != 'CONTINUE':
                event({'FINISH': 'MODEL_FINISHED', 'FAIL': 'MODEL_FAILED'}[decision.control], verification='INCONCLUSIVE')
                return
            if any(action['name'] not in ENABLED_ACTIONS for action in decision.actions):
                raise RuntimeError('ACTION_NOT_ENABLED_FOR_RESULT_LOOP')
            task_id = uuid4().hex
            model_turn['task_id'] = task_id
            behavior = decision.behavior()
            event('AWAITING_CONFIRMATION', actions=decision.actions, message=decision.message)
            logger.info(f'目标：{human}\n本轮说明：{decision.message}\n完整动作列表：\n{behavior}')
            while is_running():
                answer = read_input(f'确认 {task_id} / 拒绝 {task_id}> ').strip()
                if answer == f'拒绝 {task_id}':
                    event('USER_REJECTED', answer=answer)
                    return
                if answer == f'确认 {task_id}':
                    break
                logger.warning('未确认：请使用当前任务编号确认或拒绝。')
            if not is_running():
                event('SESSION_STOPPED')
                return
            event('USER_CONFIRMED', actions=decision.actions, answer=answer)
            goal_history.append({'role': 'user', 'kind': 'confirmation',
                                 'task_id': task_id, 'content': answer})
            obs = env.get_obs()
            if not obs.success:
                raise RuntimeError('OBSERVATION_UNAVAILABLE')
            event('EXECUTION_REQUESTED', behavior=behavior)
            try:
                obs, _, _, info = env.step(behavior)
            except RuntimeError as error:
                raise RuntimeError(f'EXECUTION_STATE_UNKNOWN: {error}') from error
            report = info.get('execution_result')
            event('EXECUTION_RETURNED', execution_result=report)
            if report is None:
                raise RuntimeError('INVALID_BEHAVIOR_RESULT')
            goal_history.append({'role': 'tool', 'kind': 'execution_result',
                                 'task_id': task_id, 'content': deepcopy(report)})
            if not report['success'] and not _needs_place_clarification(report):
                raise RuntimeError('BEHAVIOR_FAILED_OR_UNKNOWN')
        event('DECISION_LIMIT_REACHED' if is_running() else 'SESSION_STOPPED')
    except (ValueError, RuntimeError) as error:
        event('GOAL_FAILED', error=str(error))
        logger.warning(f'本轮停止，未继续派发：{error}')
    except (EOFError, KeyboardInterrupt):
        event('SESSION_STOPPED')
        raise


def _needs_place_clarification(report: dict[str, Any]) -> bool:
    '''只把正常的地点候选结果交回模型；故障及其他工具失败仍停止。'''
    steps = report.get('steps', [])
    if not steps:
        return False
    step = steps[-1]
    if step.get('name') != 'resolve_poi' or step.get('success') is not False or step.get('error') is not None:
        return False
    try:
        output = json.loads(step['output'])
        return (output.get('source') == 'resolve_poi_server'
                and output.get('schema_version') == 1 and output.get('matching_version') == 2
                and output.get('error_code') is None
                and isinstance(output.get('candidates'), list)
                and type(output.get('candidate_cnt')) is int
                and output['candidate_cnt'] == len(output['candidates'])
                and ((output.get('status') == 'AMBIGUOUS' and output['candidate_cnt'] >= 1)
                     or (output.get('status') == 'NOT_FOUND' and output['candidate_cnt'] == 0)))
    except (ValueError, TypeError, AttributeError, KeyError):
        return False
