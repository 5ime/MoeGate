"""容器构建和创建（路由入口，具体实现见 compose / single_container）。"""
import logging
import os
from typing import Any, Dict

from config.settings import AppConfig
from config.settings import config as default_config
from services.container.compose import (
    _start_from_compose_streaming,
    start_from_compose,
)
from services.container.single_container import (
    _start_from_dockerfile_streaming,
    start_from_dockerfile,
)

logger = logging.getLogger(__name__)


def _is_compose_file(file_path: str) -> bool:
    return str(file_path).endswith(('.yaml', '.yml'))


def _build_source_args(file_path: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """把请求参数摊平成两条启动链路共用的入参。

    compose 与 Dockerfile 分支原来各抄了一份参数映射，两边字段一旦写岔就会出现
    "同步能过、流式过不了"这种只在 SSE 路径上复现的问题。
    """
    if 'path' in params:
        dockerfile_dir = params['path']
    else:
        dockerfile_dir = os.path.dirname(file_path) or '.'

    return {
        'path': dockerfile_dir,
        'uid': params['uid'],
        'cmd': params.get('cmd'),
        'min_port': params['min_port'],
        'max_port': params['max_port'],
        'max_time': params['max_time'],
        'env': params.get('env', {}),
        'tag': params.get('tag'),
        'port_mappings': params.get('port_mappings'),
        'resource_limits': params.get('resource_limits'),
        'meta': params.get('meta'),
        'network': params.get('network'),
        'traffic_capture': params.get('traffic_capture'),
        'traffic_capture_services': params.get('traffic_capture_services'),
    }


def start_container_from_source(file_path: str, app_config: AppConfig = None, **params) -> Dict[str, Any]:
    """根据文件类型选择相应的启动方式

    Args:
        file_path: Docker配置文件路径
        app_config: 应用配置对象，默认使用全局配置
        **params: 容器启动参数

    Returns:
        Dict[str, Any]: 容器信息字典
    """
    if app_config is None:
        app_config = default_config

    if _is_compose_file(file_path):
        return start_from_compose(
            file_path,
            params['uid'],
            params['max_time'],
            params['env'],
            resource_limits=params.get('resource_limits'),
            app_config=app_config,
            meta=params.get('meta'),
            min_port=params.get('min_port'),
            max_port=params.get('max_port'),
            port_mappings=params.get('port_mappings'),
            traffic_capture=params.get('traffic_capture'),
            traffic_capture_services=params.get('traffic_capture_services'),
        )

    args = _build_source_args(file_path, params)
    # Dockerfile 路径不认 service 粒度；校验阶段已拒绝 traffic_capture_services
    args.pop('traffic_capture_services', None)
    return start_from_dockerfile(app_config=app_config, **args)


def start_container_from_source_streaming(file_path: str, app_config: AppConfig = None, **params):
    """与 start_container_from_source 相同，但以生成器形式逐行返回构建日志。

    Yields:
        str: 日志行（普通文本）。最后一条 yield 的值为最终的容器信息字典。
    """
    if app_config is None:
        app_config = default_config

    if _is_compose_file(file_path):
        yield from _start_from_compose_streaming(
            file_path,
            params['uid'],
            params['max_time'],
            params['env'],
            resource_limits=params.get('resource_limits'),
            app_config=app_config,
            meta=params.get('meta'),
            min_port=params.get('min_port'),
            max_port=params.get('max_port'),
            port_mappings=params.get('port_mappings'),
            traffic_capture=params.get('traffic_capture'),
            traffic_capture_services=params.get('traffic_capture_services'),
        )
        return

    args = _build_source_args(file_path, params)
    args.pop('traffic_capture_services', None)
    yield from _start_from_dockerfile_streaming(app_config=app_config, **args)
