"""容器创建公共辅助函数。"""
import logging
from typing import Any, Callable, Dict, List, Optional, Tuple

import docker

from config.settings import AppConfig
from config.settings import config as default_config
from infra.docker_retry import docker_call
from services.container.port_manager import get_port_info
from utils.creation_meta import build_creation_meta_labels
from utils.port_utils import release_port

logger = logging.getLogger(__name__)


def release_reserved_ports(ports: Optional[List[int]]) -> None:
    """释放端口预留（重复调用无副作用）。"""
    for port in ports or []:
        try:
            release_port(int(port))
        except Exception as exc:  # 释放失败只影响一次分配，不该掩盖真实错误
            logger.debug("释放端口预留失败: %s, err=%s", port, exc)


def _raise_launch_error(
    wrap_error: Optional[Callable[[str], Exception]],
    message: str,
    exc: Exception,
):
    if wrap_error is None:
        raise exc
    raise wrap_error(message) from exc


def launch_container(
    client,
    create_kwargs: Dict[str, Any],
    *,
    reserved_ports: Optional[List[int]] = None,
    create_label: str = "创建容器",
    start_label: str = "启动容器",
    wrap_error: Optional[Callable[[str], Exception]] = None,
    on_created: Optional[Callable[[Any], None]] = None,
):
    """创建并启动容器，统一处理端口预留回收与半成品清理。

    这条链路原来在 compose 与单容器的五处分支里各写了一遍，端口回收的位置
    还不一致（有的走 finally，有的在每个 except 里手写），漏掉一个分支就会把
    端口占到预留 TTL 到期。收成一处后只有「成功」和「失败」两种出口。

    Args:
        wrap_error: 把底层异常转成业务异常（返回要抛出的异常实例）；None 表示原样抛出。
        on_created: 启动成功后回调（compose 用它补网络/别名，单容器用它登记定时器）。
    """
    ports = list(reserved_ports or [])
    try:
        container = docker_call(
            lambda: client.containers.create(**create_kwargs),
            label=create_label,
        )
    except Exception as exc:
        release_reserved_ports(ports)
        _raise_launch_error(wrap_error, f"创建容器失败: {exc}", exc)

    try:
        docker_call(container.start, label=start_label)
    except Exception as exc:
        release_reserved_ports(ports)
        try:
            container.remove(force=True)
        except Exception:
            pass
        _raise_launch_error(wrap_error, f"启动容器失败: {exc}", exc)

    release_reserved_ports(ports)
    if on_created is not None:
        on_created(container)
    return container


def _extract_host_ports_from_bindings(ports: Dict[str, tuple]) -> List[int]:
    """提取端口绑定中的宿主机端口列表。"""
    host_ports: List[int] = []
    for host_binding in (ports or {}).values():
        if isinstance(host_binding, tuple) and len(host_binding) >= 2:
            host_port = host_binding[1]
            try:
                host_ports.append(int(host_port))
            except (TypeError, ValueError):
                continue
    return host_ports


def build_port_info(ports: Dict[str, tuple], container) -> Dict[str, str]:
    """从预期的端口映射或容器属性构建端口信息

    优先使用创建参数中的 ports（可靠、无需等待容器网络就绪）；
    若无法获取，则回退到容器属性并在必要时 reload。
    """
    port_info: Dict[str, str] = {}
    try:
        for container_port, host_port_tuple in (ports or {}).items():
            if isinstance(host_port_tuple, tuple) and len(host_port_tuple) >= 2:
                host_port = host_port_tuple[1]
                if host_port:
                    port_info[container_port] = str(host_port)
        if port_info:
            return port_info
    except Exception as e:
        logger.debug("从 ports 构建端口信息失败，将回退到容器属性: %s", e)

    # 回退：从容器属性读取
    try:
        port_info = get_port_info(container) or {}
        if port_info:
            return port_info
        # 二次回退：reload 后再取
        try:
            container.reload()
            port_info = get_port_info(container) or {}
        except Exception as reload_err:
            logger.debug("容器属性重载失败: %s", reload_err)
        return port_info
    except Exception as e:
        logger.warning("从容器属性读取端口信息失败: %s", e)
        return {}


def _build_explicit_port_bindings(port_mappings: Optional[List[Tuple[str, int]]]) -> Dict[str, tuple]:
    """将显式端口映射转换为 Docker SDK 所需格式。"""
    bindings: Dict[str, tuple] = {}
    for container_port, host_port in (port_mappings or []):
        bindings[str(container_port)] = (None, int(host_port))
    return bindings



def cleanup_existing_container(client, container_name: str):
    """清理已存在的同名容器

    Args:
        client: Docker客户端对象
        container_name: 容器名称
    """
    try:
        existing = client.containers.get(container_name)
        labels = (existing.attrs or {}).get("Config", {}).get("Labels") or {}
        if str(labels.get("moegate.managed") or "").lower() != "true":
            # 防止误删宿主机上非本系统管理的容器
            logger.warning(
                "检测到同名容器但非本系统管理，拒绝清理: name=%s, id=%s",
                container_name,
                getattr(existing, "id", "unknown"),
            )
            return
        logger.warning("删除已存在的受管同名容器: %s", container_name)
        try:
            existing.stop()
            existing.remove()
        except docker.errors.NotFound:
            pass
        try:
            from utils.container_manager import get_container_manager

            manager = get_container_manager()
            manager.remove_container(existing.id)
            manager.cancel_timer(existing.id)
            manager.remove_count(existing.id)
        except Exception as cache_exc:
            logger.debug("清理同名容器缓存失败: %s", cache_exc)
    except docker.errors.NotFound:
        pass
    except docker.errors.APIError as exc:
        # 清理是尽力而为：失败时不要掩盖后续 create 的真实报错，
        # 但也别把 409/500 直接抛成创建失败，让它落到真正的冲突提示上。
        logger.warning("清理同名容器 %s 失败: %s", container_name, exc)


def build_container_create_kwargs(
    image: str,
    name: str,
    ports: Dict[str, tuple],
    command: Optional[str] = None,
    environment: Optional[Dict] = None,
    extra_labels: Optional[Dict[str, str]] = None,
    network: Optional[str] = None,
    network_aliases: Optional[List[str]] = None,
    network_mode: Optional[str] = "bridge",
    resource_limits: Optional[Dict[str, Any]] = None,
    app_config: AppConfig = None,
    ttl_seconds: Optional[int] = None,
    creation_meta: Optional[Dict[str, Any]] = None,
    volumes: Optional[Dict[str, Dict[str, str]]] = None,
    privileged: bool = False,
    cap_add: Optional[List[str]] = None,
    cap_drop: Optional[List[str]] = None,
    traffic_capture: Optional[bool] = None,
) -> Dict[str, Any]:
    """构建容器创建参数字典（公共函数）

    Args:
        image: 镜像ID或标签
        name: 容器名称
        ports: 端口绑定字典
        command: 容器启动命令
        environment: 环境变量字典
        app_config: 应用配置对象

    Returns:
        Dict[str, Any]: 容器创建参数字典
    """
    if app_config is None:
        app_config = default_config

    labels = {
        "moegate.managed": "true",
        "moegate.container_name": name,
    }
    if ttl_seconds is not None and ttl_seconds > 0:
        from utils.container_manager import EXPIRES_AT_LABEL, ContainerManager
        labels[EXPIRES_AT_LABEL] = str(ContainerManager.compute_expires_at(ttl_seconds))
    if extra_labels:
        labels.update(extra_labels)
    labels.update(build_creation_meta_labels(creation_meta))

    if traffic_capture is not None:
        # 标签不可变：落到容器上作为"这台靶机要不要抓包"的持久策略，
        # sidecar 重启 / MoeGate 重启 reconcile 时都以它为准。
        from services.container.tap import TAP_DECISION_LABEL, policy_label_value

        labels[TAP_DECISION_LABEL] = policy_label_value(bool(traffic_capture))

    create_kwargs = {
        "image": image,
        "name": name,
        "command": command,
        "detach": True,
        "ports": ports,
        "environment": environment or {},
        "labels": labels,
        "restart_policy": {"Name": "no"}
    }

    if network:
        create_kwargs["network"] = network
        # Compose 项目内按 service 名互访（web -> api）依赖网络别名。
        # MoeGate 用 SDK 直接建容器，不会像 docker compose 那样自动写 service 别名，
        # 不补这一步 `http://api:8080` 在靶机内无法解析。
        aliases = [
            str(alias).strip()
            for alias in (network_aliases or [])
            if str(alias).strip()
        ]
        if aliases:
            try:
                from docker.constants import DEFAULT_DOCKER_API_VERSION
                from docker.types import EndpointConfig

                create_kwargs["networking_config"] = {
                    network: EndpointConfig(DEFAULT_DOCKER_API_VERSION, aliases=aliases)
                }
            except Exception as exc:  # pragma: no cover - 老版本 SDK 退回仅容器名解析
                logger.warning("设置网络别名失败，将只按容器名解析: %s", exc)
    elif network_mode:
        create_kwargs["network_mode"] = network_mode

    effective_limits = resource_limits or {}
    memory_limit = effective_limits.get("memory_limit")
    if memory_limit is None:
        memory_limit = app_config.CONTAINER_MEMORY_LIMIT
    if memory_limit:
        create_kwargs["mem_limit"] = memory_limit

    cpu_limit = effective_limits.get("cpu_limit")
    if cpu_limit is None:
        cpu_limit = app_config.CONTAINER_CPU_LIMIT
    if cpu_limit is not None:
        create_kwargs["cpu_quota"] = int(float(cpu_limit) * 100000)
        create_kwargs["cpu_period"] = 100000

    cpu_shares = effective_limits.get("cpu_shares")
    if cpu_shares is None:
        cpu_shares = app_config.CONTAINER_CPU_SHARES
    if cpu_shares is not None:
        create_kwargs["cpu_shares"] = int(cpu_shares)

    if volumes:
        create_kwargs["volumes"] = volumes
    if privileged:
        create_kwargs["privileged"] = True
    if cap_add:
        create_kwargs["cap_add"] = [str(item) for item in cap_add if str(item).strip()]
    if cap_drop:
        create_kwargs["cap_drop"] = [str(item) for item in cap_drop if str(item).strip()]

    return create_kwargs
