'''独立检测 executable 入口，不初始化 ROS。'''
import argparse
import json
import sys
from pathlib import Path

from perception.contracts.inspection_model import InspectError
from perception.workflows.inspect_photo import inspect_photo


def main() -> None:
    '''从标准输入读取引用，输出单次检测结果。'''
    parser = argparse.ArgumentParser(description='检查正式照片中的人物')
    parser.add_argument('--photo-root', type=Path, required=True)
    arguments = parser.parse_args()
    try:
        result = inspect_photo(arguments.photo_root, json.load(sys.stdin))
    except InspectError as error:
        result = {'error_code': str(error)}
    print(json.dumps(result, allow_nan=False), flush=True)

if __name__ == '__main__':
    main()
