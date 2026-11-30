"""容器端口管理"""
import logging
from typing import Dict, List, Optional, Tuple

from config.settings import AppConfig
from config.settings import config as default_config
from core.exceptions import PortUnavailableError
from utils.container_manager import get_container_manager
from utils.port_utils import collect_used_ports, find_available_port

logger = logging.getLogger(__name__)


def _normalize_container_port(port_text: str) -> str:
    text = str(port_text or "").strip()
    if not text:
        return text
    if "/" not in text:
        return f"{text}/tcp"
    return text


def get_container_ports(image, min_port: int, max_port: int, app_config: AppConfig = None) -> Dict[str, tuple]:
    """获取容器端口映射

    Args:
        image: Docker镜像对象
        min_port: 最小端口号
        max_port: 最大端口号
        app_config: 应用配置对象，默认使用全局配置

    Returns:
        Dict[str, tuple]: 端口绑定字典，格式为 {容器端口: (None, 主机端口)}

    Raises:
        PortUnavailableError: 端口不可用时抛出
    """
    if app_config is None:
        app_config = default_config

    manager = get_container_manager()
    exposed = image.attrs.get("Config", {}).get("ExposedPorts", {})
    bindings = {}

    if not exposed:
        logger.warning("镜像没有暴露任何端口，将使用默认端口映射")
        exposed = {"80/tcp": {}}

    # 同一批分配共用一份已用端口快照：镜像暴露多个端口时，
    # 不必每分配一个就在全局端口锁里重新扫一遍全部容器。
    used_ports = collect_used_ports(manager.get_all_containers())
    for port in exposed:
        avail_port = find_available_port(min_port, max_port, {}, used_ports=used_ports)
        if not avail_port:
            raise PortUnavailableError(f"端口范围 {min_port}-{max_port} 内没有可用端口用于映射 {port}")
        bindings[port] = (None, avail_port)
        used_ports.add(avail_port)

    return bindings


def process_service_ports(
    service: Dict,
    app_config: AppConfig = None,
    *,
    port_mappings: Optional[List[Tuple[str, int]]] = None,
    min_port: Optional[int] = None,
    max_port: Optional[int] = None,
    containers: Optional[dict] = None,
) -> List[str]:
    """为 Compose service 生成端口映射（宿主机端口:容器端口）。"""
    if app_config is None:
        app_config = default_config

    containers = containers or {}
    allowed_min = int(app_config.MIN_PORT)
    allowed_max = int(app_config.MAX_PORT)
    min_port = int(min_port if min_port is not None else allowed_min)
    max_port = int(max_port if max_port is not None else allowed_max)
    if min_port < allowed_min:
        min_port = allowed_min
    if max_port > allowed_max:
        max_port = allowed_max

    fixed_by_container: Dict[str, int] = {}
    for container_port, host_port in port_mappings or []:
        fixed_by_container[_normalize_container_port(str(container_port))] = int(host_port)
        fixed_by_container[str(container_port).split("/")[0]] = int(host_port)

    used_ports = collect_used_ports(containers)
    new_ports: List[str] = []
    for port in service.get("ports", []) or []:
        if isinstance(port, dict):
            container_port = str(port.get("target") or port.get("container_port") or "").strip()
        else:
            port_text = str(port)
            container_port = port_text.split(":", 1)[1] if ":" in port_text else port_text
        if not container_port:
            continue

        normalized = _normalize_container_port(container_port)
        if normalized in fixed_by_container or container_port in fixed_by_container:
            host_port = fixed_by_container.get(normalized) or fixed_by_container[container_port]
            new_ports.append(f"{host_port}:{container_port}")
            continue

        available = find_available_port(min_port, max_port, {}, used_ports=used_ports)
        if available is None:
            raise PortUnavailableError()
        # 同一 service 内多个端口别选中同一个宿主机端口
        used_ports.add(available)
        new_ports.append(f"{available}:{container_port}")

    if not new_ports and fixed_by_container:
        for container_port, host_port in port_mappings or []:
            new_ports.append(f"{host_port}:{str(container_port).split('/')[0]}")

    return new_ports


def get_port_info(container) -> Dict[str, str]:
    """获取容器端口信息

    Args:
        container: Docker容器对象

    Returns:
        Dict[str, str]: 端口映射字典，格式为 {容器端口: 主机端口}
    """
    try:
        attrs = getattr(container, '_attrs', None) or container.attrs
        ports = attrs.get("NetworkSettings", {}).get("Ports", {})
        info = {}

        for port, mappings in ports.items():
            if mappings:
                for mapping in mappings:
                    # 比较 Docker 回传的 HostIp 值，不是绑定地址
                    if isinstance(mapping, dict) and mapping.get("HostIp") == "0.0.0.0":  # nosec B104
                        info[port] = mapping.get("HostPort", "")
                        break

        return info
    except Exception as e:
        logger.debug("获取容器端口信息失败: %s", e)
        return {}
