'''核对和保存行为结果，不参与任务规划。'''
import json
from pathlib import Path
from typing import Any
from uuid import uuid4


def deliver_result(message: str, success: bool, info: int, status: str, result_dir: Path, logger: Any) -> dict[str, Any] | None:
    '''返回已核对执行报告；保存失败不丢弃事实，无效封装则返回 None。'''
    try:
        report = json.loads(message)
        if (
            not isinstance(report, dict) or type(report.get('schema_version')) is not int
            or report['schema_version'] != 1 or not isinstance(report.get('summary'), str)
            or not isinstance(report.get('steps'), list)
        ):
            raise ValueError('invalid result envelope')
        for index, step in enumerate(report['steps'], start=1):
            if (
                not isinstance(step, dict) or type(step.get('index')) is not int
                or step['index'] != index or not isinstance(step.get('name'), str)
                or not step['name'] or not {'success', 'output', 'error'} <= step.keys()
                or (step['success'] is not None and type(step['success']) is not bool)
                or (step['output'] is not None and not isinstance(step['output'], str))
                or (step['error'] is not None and not isinstance(step['error'], str))
                or (step['success'] is None and (
                    step['output'] is not None or not step['error']
                ))
                or (step['success'] is not None and (
                    step['output'] is None or step['error'] is not None
                ))
            ):
                raise ValueError('invalid step result')
    except (ValueError, TypeError) as error:
        logger.error(f'INVALID_BEHAVIOR_RESULT: {error}; {status}：{message}')
        return None
    logger.info(f'{status}：{report["summary"]}')
    for step in report['steps']:
        logger.info(
            f'动作结果[{step["index"]}] {step["name"]} success={step["success"]}: '
            f'{step["output"] if step["output"] is not None else step["error"]}'
        )
    report = {
        'schema_version': 1, 'success': success, 'info': info,
        'summary': report['summary'], 'steps': report['steps'],
    }
    path = result_dir / f'{uuid4().hex}.json'
    created = False
    try:
        result_dir.mkdir(parents=True, exist_ok=True)
        with path.open('x', encoding='utf-8') as stream:
            created = True
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
    except OSError as error:
        logger.error(f'BEHAVIOR_RESULT_SAVE_FAILED: {error}')
        if created:
            try:
                path.unlink()
            except OSError as cleanup_error:
                logger.error(f'不完整结果文件清理失败：{path}: {cleanup_error}')
        return report
    logger.info(f'行为结果文件：{path}')
    return report
