"""单容器启动：镜像直启与 Dockerfile 启动。"""
import logging
import random
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from config.settings import AppConfig
from config.settings import config as default_config
from core.exceptions import DockerConnectionError, ImageBuildError, PortUnavailableError
from infra.docker import ensure_client
from services.container.container_create import (
    _build_explicit_port_bindings,
    _extract_host_ports_from_bindings,
    build_container_create_kwargs,
    build_port_info,
    cleanup_existing_container,
    launch_container,
)
from services.container.image_workflow import (
    build_or_get_image,
    build_or_get_image_streaming,
    ensure_image_available,
    ensure_image_available_streaming,
)
from services.container.port_manager import get_container_ports
from utils.container_manager import get_container_manager
from utils.docker_image import resolve_image_reference

logger = logging.getLogger(__name__)

__all__ = [
    "ensure_image_available",
    "ensure_image_available_streaming",
    "build_or_get_image",
    "build_or_get_image_streaming",
    "start_from_image",
    "start_from_image_streaming",
    "start_from_dockerfile",
    "_start_from_dockerfile_streaming",
]


def _resolve_container_ports(
    image_obj,
    port_mappings: Optional[List[Tuple[str, int]]],
    min_port: int,
    max_port: int,
    app_config: AppConfig,
) -> Dict[str, tuple]:
    """确定端口绑定：显式映射优先，否则从端口池分配。"""
    if port_mappings:
        return _build_explicit_port_bindings(port_mappings)
    try:
        return get_container_ports(image_obj, min_port, max_port, app_config)
    except PortUnavailableError:
        raise PortUnavailableError(f"端口范围 {min_port}-{max_port} 内没有可用端口")
    except Exception as exc:
        logger.error("获取容器端口失败: %s", exc)
        raise ImageBuildError(f"获取容器端口失败: {str(exc)}")


def _launch_single_container(
    client,
    *,
    image_id: str,
    container_name: str,
    ports: Dict[str, tuple],
    cmd: Optional[str],
    env: Dict,
    network: Optional[str],
    resource_limits: Optional[Dict[str, Any]],
    app_config: AppConfig,
    max_time: int,
    meta: Optional[Dict[str, Any]],
    traffic_capture: Optional[bool],
    meta_defaults: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """建容器 → 起容器 → 登记到期 → 拼响应（同步与流式共用）。"""
    cleanup_existing_container(client, container_name)
    create_kwargs = build_container_create_kwargs(
        image=image_id,
        name=container_name,
        ports=ports,
        command=cmd,
        environment=env,
        network=network,
        network_mode=None if network else "bridge",
        resource_limits=resource_limits,
        app_config=app_config,
        ttl_seconds=max_time,
        creation_meta=meta,
        traffic_capture=traffic_capture,
    )

    manager = get_container_manager()
    creation_meta = dict(meta or {})
    creation_meta.setdefault("container_uuid", container_name)
    for key, value in (meta_defaults or {}).items():
        if value:
            creation_meta.setdefault(key, value)

    def _register(container):
        manager.register_container(container, max_time, metadata=creation_meta)

    container = launch_container(
        client,
        create_kwargs,
        reserved_ports=_extract_host_ports_from_bindings(ports),
        wrap_error=ImageBuildError,
        on_created=_register,
    )

    port_info = build_port_info(ports, container)
    logger.debug("容器 %s 端口信息: %s", container_name, port_info)
    return {
        "container_id": container.id,
        "container_name": container_name,
        "container_uuid": container_name,
        "start_time": datetime.now().isoformat(),
        "ports": port_info,
    }


def _source_meta_defaults(
    app_config: AppConfig,
    resolved_image: Optional[str],
    path: Optional[str] = None,
) -> Dict[str, Any]:
    defaults: Dict[str, Any] = {"source_path": path} if path else {"source_image": resolved_image}
    image_source = getattr(app_config, "IMAGE_SOURCE", None)
    if path is None and image_source:
        defaults["source_image_source"] = image_source
    return defaults


def start_from_image(
    image: str,
    uid: int,
    cmd: Optional[str],
    min_port: int,
    max_port: int,
    max_time: int,
    env: Dict,
    port_mappings: Optional[List[Tuple[str, int]]] = None,
    resource_limits: Optional[Dict[str, Any]] = None,
    meta: Optional[Dict[str, Any]] = None,
    network: Optional[str] = None,
    app_config: AppConfig = None,
    traffic_capture: Optional[bool] = None,
    **_extra,
) -> Dict[str, Any]:
    """直接使用现有镜像启动容器。"""
    if app_config is None:
        app_config = default_config

    client = ensure_client()
    if not client:
        raise DockerConnectionError("Docker客户端不可用")

    resolved_image, image_obj = ensure_image_available(image, app_config=app_config, client=client)
    ports = _resolve_container_ports(image_obj, port_mappings, min_port, max_port, app_config)

    return _launch_single_container(
        client,
        image_id=image_obj.id,
        container_name=uid,
        ports=ports,
        cmd=cmd,
        env=env,
        network=network,
        resource_limits=resource_limits,
        app_config=app_config,
        max_time=max_time,
        meta=meta,
        traffic_capture=traffic_capture,
        meta_defaults=_source_meta_defaults(app_config, resolved_image),
    )


def start_from_image_streaming(
    image: str,
    uid,
    cmd: Optional[str],
    min_port: int,
    max_port: int,
    max_time: int,
    env: Dict,
    port_mappings: Optional[List[Tuple[str, int]]] = None,
    resource_limits: Optional[Dict[str, Any]] = None,
    meta=None,
    network: Optional[str] = None,
    app_config: AppConfig = None,
    traffic_capture: Optional[bool] = None,
    **_extra,
):
    """直接使用镜像启动容器（流式版本）。"""
    if app_config is None:
        app_config = default_config

    client = ensure_client()
    if not client:
        raise DockerConnectionError("Docker客户端不可用")

    image_source = getattr(app_config, "IMAGE_SOURCE", None)
    resolved_image = resolve_image_reference(image, image_source)
    yield f"正在检查镜像: {resolved_image}"
    image_stream = ensure_image_available_streaming(
        image,
        app_config=app_config,
        client=client,
    )
    while True:
        try:
            line = next(image_stream)
            yield line
        except StopIteration as stop:
            resolved_image, image_obj = stop.value
            break

    if port_mappings:
        yield "镜像就绪，正在应用固定端口映射..."
    else:
        yield "镜像就绪，正在分配端口..."
    ports = _resolve_container_ports(image_obj, port_mappings, min_port, max_port, app_config)

    yield "正在创建容器..."
    result = _launch_single_container(
        client,
        image_id=image_obj.id,
        container_name=uid,
        ports=ports,
        cmd=cmd,
        env=env,
        network=network,
        resource_limits=resource_limits,
        app_config=app_config,
        max_time=max_time,
        meta=meta,
        traffic_capture=traffic_capture,
        meta_defaults=_source_meta_defaults(app_config, resolved_image),
    )
    yield "容器启动成功"
    yield result


def start_from_dockerfile(
    path: str,
    uid: int,
    cmd: Optional[str],
    min_port: int,
    max_port: int,
    max_time: int,
    env: Dict,
    tag: Optional[str],
    port_mappings: Optional[List[Tuple[str, int]]] = None,
    resource_limits: Optional[Dict[str, Any]] = None,
    meta: Optional[Dict[str, Any]] = None,
    network: Optional[str] = None,
    app_config: AppConfig = None,
    traffic_capture: Optional[bool] = None,
) -> Dict[str, Any]:
    """从 Dockerfile 启动容器。"""
    if app_config is None:
        app_config = default_config

    client = ensure_client()
    if not client:
        raise DockerConnectionError("Docker客户端不可用")

    image = build_or_get_image(path, tag)
    ports = _resolve_container_ports(image, port_mappings, min_port, max_port, app_config)

    return _launch_single_container(
        client,
        image_id=image.id,
        container_name=uid,
        ports=ports,
        cmd=cmd,
        env=env,
        network=network,
        resource_limits=resource_limits,
        app_config=app_config,
        max_time=max_time,
        meta=meta,
        traffic_capture=traffic_capture,
        meta_defaults=_source_meta_defaults(app_config, None, path=path),
    )


def _start_from_dockerfile_streaming(
    path: str,
    uid,
    cmd,
    min_port: int,
    max_port: int,
    max_time: int,
    env: Dict,
    tag,
    port_mappings: Optional[List[Tuple[str, int]]] = None,
    resource_limits: Optional[Dict[str, Any]] = None,
    meta=None,
    network: Optional[str] = None,
    app_config: AppConfig = None,
    traffic_capture: Optional[bool] = None,
):
    """从 Dockerfile 启动容器（流式版本）。"""
    if app_config is None:
        app_config = default_config

    client = ensure_client()
    if not client:
        raise DockerConnectionError("Docker客户端不可用")

    resolved_tag = tag or f"dynamic-container-{random.randint(100000, 999999)}"

    yield "正在构建镜像..."
    image = None
    for line in build_or_get_image_streaming(path, resolved_tag):
        if line == "__IMAGE_READY__":
            image = client.images.get(resolved_tag)
            continue
        yield line

    if image is None:
        image = build_or_get_image(path, resolved_tag)

    if port_mappings:
        yield "镜像就绪，正在应用固定端口映射..."
    else:
        yield "镜像就绪，正在分配端口..."
    ports = _resolve_container_ports(image, port_mappings, min_port, max_port, app_config)

    yield "正在创建容器..."
    result = _launch_single_container(
        client,
        image_id=image.id,
        container_name=uid,
        ports=ports,
        cmd=cmd,
        env=env,
        network=network,
        resource_limits=resource_limits,
        app_config=app_config,
        max_time=max_time,
        meta=meta,
        traffic_capture=traffic_capture,
        meta_defaults=_source_meta_defaults(app_config, None, path=path),
    )
    yield "容器启动成功"
    yield result
