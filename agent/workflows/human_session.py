'''ROS-LLM 有人轮次：每轮仍等待操作员，不自主续跑。'''
from collections.abc import Callable
from typing import Any


def run_session(env: Any, agent: Any, input_reader: Callable[[str], str], *, is_running: Callable[[], bool], logger: Any) -> None:
    '''先观察，再处理人工输入，执行后更新观察。'''
    obs = env.get_obs()
    previous_turn = None
    read_input = input_reader
    while is_running():
        try:
            human = read_input('任务> ')
        except (EOFError, KeyboardInterrupt):
            break
        if not human.strip():
            continue
        try:
            result = agent.get_action(human, obs, previous_turn=previous_turn)
        except RuntimeError as error:
            previous_turn = {'human_input': human, 'execution_result': None, 'error_code': 'DECISION_UNAVAILABLE'}
            logger.warning(f'模型调用失败，未派发行为：{error}')
            obs = env.get_obs()
            continue
        if not result.success:
            previous_turn = {'human_input': human, 'execution_result': None, 'error_code': 'DECISION_FAILED'}
            logger.warning(f'本轮决策失败，未派发行为：{result.info}')
            obs = env.get_obs()
            continue
        try:
            behavior = agent.extract_behavior(result)
        except ValueError as error:
            previous_turn = {'human_input': human, 'execution_result': None, 'error_code': 'INVALID_BEHAVIOR_RESPONSE'}
            logger.warning(f'行为提取失败，未派发行为：{error}')
            obs = env.get_obs()
            continue
        logger.info(f'behavior_source={result.info}')
        try:
            obs, reward, done, info = env.step(behavior)
        except RuntimeError as error:
            previous_turn = {'human_input': human, 'requested_behavior': behavior,
                             'execution_result': None, 'error_code': 'EXECUTION_STATE_UNKNOWN'}
            logger.warning(f'行为服务调用失败，执行状态未知：{error}')
            obs = env.get_obs()
            continue
        report = info.get('execution_result')
        previous_turn = {'human_input': human, 'requested_behavior': behavior, 'execution_result': report,
                         'error_code': None if report is not None else 'INVALID_BEHAVIOR_RESULT'}
        logger.debug(f'behavior_reward={reward} done={done} info={info}')
