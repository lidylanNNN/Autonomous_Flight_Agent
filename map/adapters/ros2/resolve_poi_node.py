'''将独立地图查询能力暴露为只读 ROS 原子动作服务。'''
from __future__ import annotations

import json
from pathlib import Path

from rclpy.node import Node
from rosllm_srvs.srv import AtomicAction

from map.components.catalog import Catalog


class ResolvePoiServer(Node):
    '''持有地图目录并提供查询，不引用 Agent、飞行或 PX4 实现。'''

    def __init__(self, path: Path) -> None:
        '''启动时校验完整目录；校验失败不创建服务。'''
        catalog = Catalog(path)
        super().__init__('resolve_poi_server')
        self.catalog = catalog
        self.create_service(AtomicAction, 'resolve_poi', self.resolve_poi)
        self.get_logger().info(f'catalog_sha256={catalog.sha256}; place_cnt={catalog.place_cnt}')

    def resolve_poi(self, request: AtomicAction.Request,
                    response: AtomicAction.Response) -> AtomicAction.Response:
        '''只读取 input，前项输出不作为地图数据或查询参数。'''
        output = self.catalog.resolve(request.input)
        response.success = output['status'] == 'UNIQUE'
        response.output = json.dumps(output, ensure_ascii=False, allow_nan=False, sort_keys=True)
        self.get_logger().info(f'查询结果 status={output["status"]} candidate_cnt={output["candidate_cnt"]}')
        return response
