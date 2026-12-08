'''在发布校园任务 UI 前，只读核对实际服务、地面观察及相机参数。'''
import argparse
import json
import time
from pathlib import Path

import rclpy
from rosllm_srvs.srv import LLM, AtomicAction, ExecuteBehavior, Observation

from agent.components.behavior_parser import ENABLED_ACTIONS


def main() -> None:
    '''等待正式服务，取得真实只读响应；不调用模型或 AtomicAction。'''
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    rclpy.init()
    node = rclpy.create_node('purdue_task_readiness')
    try:
        for kind, name in [(AtomicAction, name) for name in sorted(ENABLED_ACTIONS)] + [
            (ExecuteBehavior, 'execute_behavior'), (LLM, 'call_llm')]:
            client = node.create_client(kind, name)
            if not client.wait_for_service(timeout_sec=10):
                raise RuntimeError(f'服务未就绪：{name}')
            node.destroy_client(client)
        observation = node.create_client(Observation, 'get_observation')
        camera = node.create_client(Observation, 'get_camera_observation')
        for client in (observation, camera):
            if not client.wait_for_service(timeout_sec=10):
                raise RuntimeError(f'服务未就绪：{client.srv_name}')
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            responses = []
            for client in (observation, camera):
                future = client.call_async(Observation.Request())
                rclpy.spin_until_future_complete(node, future, timeout_sec=2)
                responses.append(future.result() if future.done() else None)
            state_response, camera_response = responses
            if state_response and camera_response and state_response.success and camera_response.success:
                state = json.loads(state_response.observation.splitlines()[-1])
                if (state['landed'] and not state['armed'] and state['position_valid']
                        and state.get('local_position_reference') is not None
                        and 0 <= state['state_age_ms'] <= 1000):
                    args.output.write_text(json.dumps({
                        'ready': True, 'services': sorted(ENABLED_ACTIONS),
                        'observation_source': state_response.source,
                        'camera_source': camera_response.source,
                        'state': state, 'camera_parameters': json.loads(camera_response.observation),
                        'checked_at': time.time(), 'model_called': False, 'physical_actions_called': False,
                    }, ensure_ascii=False, indent=2) + '\n')
                    print('真实地面观察、相机参数及任务服务已就绪；未调用模型或物理动作。')
                    return
            time.sleep(0.2)
        raise RuntimeError('地面观察或相机参数尚未有效；未开放任务 UI')
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
