"""容器信息查询"""
import logging
from typing import Any, Dict, Optional

from docker.errors import NotFound

from config.settings import config as default_config
from core.exceptions import ContainerNotFoundError
from infra.docker import ensure_client
from middleware import identity
from services.container.port_manager import get_port_info

logger = logging.getLogger(__name__)


def _labels_of(container) -> Dict[str, str]:
    return ((getattr(container, "attrs", None) or {}).get("Config") or {}).get("Labels") or {}


def _effective_owner(container) -> Optional[str]:
    """标签优先；无标签时读认领覆盖（孤儿治理）。"""
    from utils.ownership_store import resolve_owner

    labels = _labels_of(container)
    return resolve_owner(getattr(container, "id", "") or "", labels.get("moegate.owner"))


def _visible(container) -> bool:
    """当前身份是否可见/可操作该容器。"""
    return identity.owner_allowed(_effective_owner(container))


def _forbidden(container_id: str) -> ContainerNotFoundError:
    # 归属不符统一按"不存在"返回：不泄露别人靶机的存在性
    logger.warning("归属校验失败，按不存在处理: container=%s", container_id)
    return ContainerNotFoundError(container_id)


def _parse_docker_env(env_list) -> Dict[str, str]:
    parsed: Dict[str, str] = {}
    for item in env_list or []:
        text = str(item)
        if "=" in text:
            key, value = text.split("=", 1)
            parsed[key] = value
        else:
            parsed[text] = ""
    return parsed


def sort_compose_container_details(items):
    return sorted(
        items,
        key=lambda item: (
            str(item.get("compose_service") or ""),
            str(item.get("container_name") or ""),
        ),
    )


def _add_frp_mapping_info(container_info: Dict[str, Any], app_config):
    """在容器信息中添加FRP映射地址信息

    根据容器名称反查FRP配置中的代理配置，获取映射地址。

    Args:
        container_info: 容器信息字典
        app_config: 应用配置对象
    """
    if not app_config.ENABLE_FRP:
        return

    container_name = container_info.get('container_name')
    if not container_name:
        return

    try:
        from services.frp.client import get_frp_config
        from services.frp.parser import list_proxies_for_container
        from services.frp.utils import proxy_config_to_api

        config_content = get_frp_config()
        proxy_configs = list_proxies_for_container(container_name, config_content)
        if not proxy_configs:
            logger.debug("容器 %s 的FRP代理配置未找到", container_name)
            return

        api_entries = [
            proxy_config_to_api(
                item,
                compose_service=container_info.get("compose_service"),
                compose_project_id=container_info.get("compose_project_id"),
            )
            for item in proxy_configs
        ]
        container_info['frp_proxy_configs'] = api_entries
        logger.info(
            "成功为容器 %s 添加 %d 条 FRP 映射信息",
            container_name,
            len(api_entries),
        )
    except Exception as e:
        logger.debug("获取容器 %s 的FRP映射信息失败: %s", container_name, e)


def get_container_info(container, *, include_environment: bool = True) -> Dict[str, Any]:
    """获取单个容器信息

    Args:
        container: Docker容器对象
        include_environment: 是否返回完整 environment；False 时仅返回 environment_keys

    Returns:
        Dict[str, Any]: 容器信息字典
    """
    try:
        if not hasattr(container, '_attrs') or not container._attrs:
            container.reload()
        container_name = container.name

        started_at = (
            container.attrs.get('State', {}).get('StartedAt')
            or container.attrs.get('Created')
            or ''
        )

        labels = container.attrs.get("Config", {}).get("Labels") or {}
        env_list = container.attrs.get("Config", {}).get("Env") or []
        parsed_env = _parse_docker_env(env_list)

        container_data = {
            "container_id": container.id,
            "container_name": container_name,
            "container_uuid": container_name,  # UUID格式的容器名称
            "status": getattr(container, 'status', 'unknown'),
            "ports": get_port_info(container),
            "start_time": started_at,
            "compose_project_id": labels.get("moegate.compose_project_id"),
            "compose_service": labels.get("moegate.compose_service"),
        }
        if include_environment:
            container_data["environment"] = parsed_env
        else:
            container_data["environment_keys"] = sorted(parsed_env.keys())
        _add_frp_mapping_info(container_data, default_config)
        from services.container.connection_summary import attach_connection_summary

        attach_connection_summary(container_data, default_config)
        return container_data
    except Exception:
        logger.exception("获取容器信息失败: %s", getattr(container, 'id', 'unknown'))
        raise


def list_containers() -> Dict[str, Any]:
    """获取容器列表

    Returns:
        Dict[str, Any]: 包含容器列表的字典，格式为 {"total": int, "containers": List[Dict]}
    """
    client = ensure_client()
    if not client:
        return {"total": 0, "containers": []}

    managed_containers = client.containers.list(
        all=True,
        filters={"label": "moegate.managed=true"},
        ignore_removed=True,
    )
    scoped = identity.scope_active()
    containers = [item for item in managed_containers if _visible(item)] if scoped else managed_containers

    info = []
    running_count = 0
    compose_count = 0
    for container in containers:
        try:
            if not hasattr(container, '_attrs') or not container._attrs:
                container.reload()
            labels = container.attrs.get('Config', {}).get('Labels') or {}
            compose_project_id = labels.get('moegate.compose_project_id')
            started_at = (
                container.attrs.get('State', {}).get('StartedAt')
                or container.attrs.get('Created')
                or ''
            )
            status = getattr(container, 'status', 'unknown')
            if str(status).lower() == 'running':
                running_count += 1
            if compose_project_id:
                compose_count += 1

            container_info = {
                "id": container.id,
                "name": container.name,
                "status": status,
                "start_time": started_at,
                "ports": get_port_info(container),
                "managed": labels.get('moegate.managed') == 'true',
            }
            if compose_project_id:
                container_info['compose_project_id'] = compose_project_id
            owner = _effective_owner(container)
            if owner:
                container_info['owner'] = owner
            info.append(container_info)
        except Exception as e:
            logger.warning("获取容器 %s 信息失败: %s", getattr(container, 'id', 'unknown'), e)

    return {
        "total": len(info),
        "running": running_count,
        "standalone": max(0, len(info) - compose_count),
        "compose": compose_count,
        "fallback_all": False,
        "scoped": scoped,
        "containers": info,
    }


def get_container_detail(container_id: str, *, verbose: bool = False) -> Dict[str, Any]:
    """根据容器ID获取容器详情（直接查询Docker）。"""
    client = ensure_client()
    if not client:
        raise ContainerNotFoundError(container_id)

    try:
        container = client.containers.get(container_id)
        labels = _labels_of(container)
        if labels.get('moegate.managed') != 'true':
            raise ContainerNotFoundError(container_id)
        if not _visible(container):
            raise _forbidden(container_id)
        return get_container_info(container, include_environment=verbose)
    except NotFound:
        raise ContainerNotFoundError(container_id)


def get_compose_project_detail(compose_project_id: str, *, verbose: bool = False) -> Dict[str, Any]:
    """根据 compose 项目 ID 获取项目详情。"""
    client = ensure_client()
    if not client:
        raise ContainerNotFoundError(compose_project_id)

    containers = client.containers.list(
        all=True,
        filters={
            "label": [
                "moegate.managed=true",
                f"moegate.compose_project_id={compose_project_id}",
            ]
        },
        ignore_removed=True,
    )
    if not containers:
        raise ContainerNotFoundError(compose_project_id)
    if identity.scope_active() and not all(_visible(item) for item in containers):
        raise _forbidden(compose_project_id)

    container_details = [
        get_container_info(container, include_environment=verbose) for container in containers
    ]
    status_summary: Dict[str, int] = {}
    for item in container_details:
        status = str(item.get("status") or "unknown")
        status_summary[status] = status_summary.get(status, 0) + 1

    return {
        "compose_project_id": compose_project_id,
        "total": len(container_details),
        "status_summary": status_summary,
        "containers": container_details,
    }



def _managed_container_or_raise(client, container_id: str):
    try:
        container = client.containers.get(container_id)
    except NotFound:
        raise ContainerNotFoundError(container_id)
    labels = _labels_of(container)
    if labels.get('moegate.managed') != 'true':
        raise ContainerNotFoundError(container_id)
    if not _visible(container):
        raise _forbidden(container_id)
    return container


def get_container_stats(container_id: str) -> Dict[str, Any]:
    """一次性采样容器资源占用（docker stats 同口径，约 1 秒）。

    只在详情弹窗按需调用：对全部容器轮询 stats 每条要 1 秒，30 台就是 30 秒。
    """
    client = ensure_client()
    if not client:
        raise ContainerNotFoundError(container_id)

    container = _managed_container_or_raise(client, container_id)
    status = str(getattr(container, "status", "") or "")
    if status.lower() != "running":
        return {"running": False, "status": status or "unknown"}

    raw = container.stats(stream=False) or {}

    memory_stats = raw.get("memory_stats") or {}
    usage = int(memory_stats.get("usage") or 0)
    limit = int(memory_stats.get("limit") or 0)
    cache = int((memory_stats.get("stats") or {}).get("inactive_file") or 0)
    memory_usage = max(0, usage - cache)

    cpu_stats = raw.get("cpu_stats") or {}
    pre_stats = raw.get("precpu_stats") or {}
    cpu_total = int((cpu_stats.get("cpu_usage") or {}).get("total_usage") or 0)
    pre_cpu_total = int((pre_stats.get("cpu_usage") or {}).get("total_usage") or 0)
    system_total = int(cpu_stats.get("system_cpu_usage") or 0)
    pre_system_total = int(pre_stats.get("system_cpu_usage") or 0)
    online_cpus = int(cpu_stats.get("online_cpus") or 0)
    if not online_cpus:
        online_cpus = len((cpu_stats.get("cpu_usage") or {}).get("percpu_usage") or []) or 1

    cpu_percent = 0.0
    cpu_delta = cpu_total - pre_cpu_total
    system_delta = system_total - pre_system_total
    if cpu_delta > 0 and system_delta > 0:
        cpu_percent = round((cpu_delta / system_delta) * online_cpus * 100.0, 2)

    network_rx = network_tx = 0
    for item in (raw.get("networks") or {}).values():
        network_rx += int((item or {}).get("rx_bytes") or 0)
        network_tx += int((item or {}).get("tx_bytes") or 0)

    block_read = block_write = 0
    for item in (raw.get("blkio_stats") or {}).get("io_service_bytes_recursive") or []:
        op = str((item or {}).get("op") or "").lower()
        value = int((item or {}).get("value") or 0)
        if op == "read":
            block_read += value
        elif op == "write":
            block_write += value

    pids = int((raw.get("pids_stats") or {}).get("current") or 0)

    return {
        "running": True,
        "status": status or "running",
        "cpu_percent": cpu_percent,
        "online_cpus": online_cpus,
        "memory_usage": memory_usage,
        "memory_limit": limit,
        "memory_percent": round((memory_usage / limit) * 100.0, 2) if limit else 0.0,
        "network_rx": network_rx,
        "network_tx": network_tx,
        "block_read": block_read,
        "block_write": block_write,
        "pids": pids,
    }
