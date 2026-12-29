"""Compose 项目启动编排。"""
import hashlib
import logging
import os
import re
import time
import uuid
from typing import Any, Dict, Iterator, List, Optional, Tuple

import yaml

from config.settings import AppConfig
from config.settings import config as default_config
from core.exceptions import (
    ContainerServiceError,
    DockerConnectionError,
    ImageBuildError,
    InvalidPathError,
    ValidationError,
)
from infra.docker import ensure_client
from services.container.compose_env import (
    apply_compose_service_env,
    collect_service_var_references,
)
from services.container.compose_policy import (
    order_compose_services,
    prepare_compose_services_policy,
)
from services.container.compose_volumes import resolve_compose_service_volumes
from services.container.container_create import (
    build_container_create_kwargs,
    cleanup_existing_container,
    launch_container,
)
from services.container.info import get_container_info
from services.container.network_pool import ensure_compose_networks as _ensure_compose_networks
from services.container.port_manager import process_service_ports
from services.container.resource_limits import (
    normalize_cpu_limit,
    normalize_cpu_shares,
    normalize_memory_limit,
)
from services.container.single_container import (
    build_or_get_image,
    build_or_get_image_streaming,
    ensure_image_available,
    ensure_image_available_streaming,
)
from utils.container_manager import get_container_manager
from utils.docker_image import resolve_image_reference
from utils.path_validator import validate_path

logger = logging.getLogger(__name__)

_COMPOSE_DEFAULT_IMAGE_MAX_LEN = 128


def _wait_service_running(container, service_name: str, app_config: AppConfig) -> Optional[str]:
    """按 depends_on 启动后等 running；不做 healthcheck，超时仅 warning。"""
    timeout = int(getattr(app_config, "COMPOSE_DEPENDENCY_WAIT_SEC", 0) or 0)
    if timeout <= 0:
        return None

    deadline = time.time() + timeout
    last_status = "unknown"
    while time.time() < deadline:
        try:
            container.reload()
            last_status = str(getattr(container, "status", "") or "unknown")
        except Exception as exc:
            last_status = f"reload_error:{exc}"
            time.sleep(0.4)
            continue
        if last_status == "running":
            return None
        if last_status in {"exited", "dead"}:
            msg = f"Compose 服务 {service_name} 就绪等待期间变为 {last_status}，后续依赖可能尚未可用"
            logger.warning(msg)
            return msg
        time.sleep(0.4)

    msg = f"Compose 服务 {service_name} 在 {timeout}s 内未进入 running（最后状态: {last_status}）"
    logger.warning(msg)
    return msg


_COMPOSE_IMAGE_INVALID_RE = re.compile(r"[^a-z0-9._-]+")
_COMPOSE_IMAGE_MULTI_SEP_RE = re.compile(r"-{2,}")


def _sanitize_compose_image_token(raw: str, *, fallback: str = "compose") -> str:
    text = str(raw or "").strip().lower().replace("\\", "/").replace("/", "-").replace(".", "-")
    text = _COMPOSE_IMAGE_INVALID_RE.sub("-", text)
    text = _COMPOSE_IMAGE_MULTI_SEP_RE.sub("-", text).strip(".-")
    return text or fallback


def _compose_project_relpath(compose_path: str) -> str:
    compose_dir = os.path.dirname(os.path.abspath(compose_path))
    fallback = os.path.basename(compose_dir) or "compose"
    base = os.path.realpath(getattr(default_config, "ALLOWED_BASE_DIR", "") or "")
    if not base:
        return fallback
    try:
        rel = os.path.relpath(compose_dir, base)
    except ValueError:
        return fallback
    if rel in (".", "") or rel.startswith("..") or os.path.isabs(rel):
        return fallback
    return rel.replace("\\", "/")


def _default_compose_image_name(compose_path: str, service_name: str) -> str:
    """末级目录 + service + relpath 短 hash：可读且跨路径不撞名。"""
    rel = _compose_project_relpath(compose_path)
    digest = hashlib.sha1(rel.encode("utf-8"), usedforsecurity=False).hexdigest()[:8]
    leaf = _sanitize_compose_image_token(rel.rsplit("/", 1)[-1])
    service = _sanitize_compose_image_token(service_name, fallback="service")
    body = leaf if leaf == service else f"{leaf}-{service}"
    max_body = _COMPOSE_DEFAULT_IMAGE_MAX_LEN - 1 - len(digest)
    if len(body) > max_body:
        body = body[:max_body].rstrip(".-") or "compose"
    return f"{body}-{digest}"


def _resolve_compose_service_image(compose_path: str, service_name: str, service: Dict[str, Any]) -> str:
    explicit = service.get("image")
    if explicit is not None and str(explicit).strip():
        return str(explicit).strip()
    return _default_compose_image_name(compose_path, service_name)


def _resolve_and_validate_compose_build(compose_path: str, build_spec) -> Tuple[str, Optional[str]]:
    """解析 Compose build 配置，返回 (context 绝对路径, dockerfile 相对 context 或 None)。"""
    dockerfile: Optional[str] = None
    if isinstance(build_spec, dict):
        context = build_spec.get("context", ".")
        raw_dockerfile = build_spec.get("dockerfile")
        if raw_dockerfile is not None:
            dockerfile = str(raw_dockerfile)
    elif isinstance(build_spec, str):
        context = build_spec
    else:
        raise ImageBuildError("build 配置格式无效")

    if not isinstance(context, str):
        raise ImageBuildError("build.context 必须是字符串")

    compose_dir = os.path.dirname(os.path.abspath(compose_path))
    if os.path.isabs(context):
        candidate = os.path.normpath(context)
    else:
        candidate = os.path.normpath(os.path.join(compose_dir, context))

    try:
        validated_context = validate_path(candidate)
    except InvalidPathError as exc:
        raise ImageBuildError(str(exc)) from exc

    if dockerfile:
        dockerfile_abs = os.path.normpath(os.path.join(validated_context, dockerfile))
        try:
            validate_path(dockerfile_abs)
        except InvalidPathError as exc:
            raise ImageBuildError(str(exc)) from exc

    return validated_context, dockerfile


def _load_compose_services(compose_path: str) -> Tuple[Dict[str, Any], Dict[str, Any], List[str], List[Tuple[str, Dict[str, Any]]]]:
    """加载 compose 文件并完成策略校验与服务排序。"""
    with open(compose_path, "r", encoding="utf-8") as f:
        content = yaml.safe_load(f) or {}

    services = content.get("services", {}) or {}
    compose_warnings, policy_error = prepare_compose_services_policy(services)
    if policy_error:
        raise ValidationError(policy_error)
    for warning in compose_warnings:
        logger.warning("Compose 配置提示: %s", warning)

    try:
        ordered_services = order_compose_services(services)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc

    return content, services, compose_warnings, ordered_services


def _shared_flag_warning(
    services: Dict[str, Any],
    env: Optional[Dict[str, Any]],
    multi_service: bool,
) -> Optional[str]:
    """多容器题目调用方未下发 FLAG 时返回提示文案，供日志与 API 响应复用。

    此时引用 ${FLAG} 的 service 会各自生成随机值，平台侧无法校验，题目必然判错。
    """
    if not multi_service:
        return None
    if str(dict(env or {}).get("FLAG") or "").strip():
        return None
    if not any("FLAG" in collect_service_var_references(service) for service in services.values()):
        return None
    return (
        "多容器项目未下发 FLAG：引用 ${FLAG} 的 service 已各自生成随机 flag，平台无法校验；"
        "需要每容器独立 flag 时请改用不同的自定义变量名（如 ${WEB_FLAG} / ${DB_FLAG}）各自下发"
    )


def _normalize_cap_list(raw: Any) -> Optional[List[str]]:
    if raw is None:
        return None
    if isinstance(raw, (list, tuple, set)):
        values = [str(item).strip() for item in raw if str(item).strip()]
        return values or None
    text = str(raw).strip()
    return [text] if text else None


def _resolve_service_resource_limits(
    service: Dict[str, Any],
    service_name: str,
    base_limits: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """合并单个 service 的资源限制：请求传参 > compose 字段 > MoeGate 默认值。"""
    limits = dict(base_limits or {})

    raw = service.get("mem_limit")
    if raw is not None and not (isinstance(raw, str) and not raw.strip()):
        compose_memory = normalize_memory_limit(raw, field=f"服务 {service_name} 的 mem_limit")
        limits.setdefault("memory_limit", compose_memory)

    raw = service.get("cpus")
    if raw is not None and not (isinstance(raw, str) and not raw.strip()):
        compose_cpu = normalize_cpu_limit(raw, field=f"服务 {service_name} 的 cpus")
        limits.setdefault("cpu_limit", compose_cpu)

    raw = service.get("cpu_shares")
    if raw is not None and not (isinstance(raw, str) and not raw.strip()):
        compose_shares = normalize_cpu_shares(raw, field=f"服务 {service_name} 的 cpu_shares")
        limits.setdefault("cpu_shares", compose_shares)

    return limits


def _build_port_bindings(port_specs: List[str], service_name: str) -> Tuple[Dict[str, tuple], List[int]]:
    """把 compose 的 ports 列表转成 SDK 绑定，并返回需要回收的宿主机端口。"""
    bindings: Dict[str, tuple] = {}
    reserved_ports: List[int] = []
    for port_spec in port_specs or []:
        parts = str(port_spec).split(":")
        if len(parts) == 2:
            host_port, container_port = parts
        elif len(parts) == 3:
            # "127.0.0.1:8080:80" 这种带监听地址的写法 compose 支持，
            # 但 MoeGate 的端口池只按宿主机端口记账，这里忽略 IP 部分但要说清楚。
            _, host_port, container_port = parts
            logger.warning(
                "Compose 服务 %s 的端口 %s 指定了监听地址，已改为监听全部网卡",
                service_name,
                port_spec,
            )
        else:
            logger.warning(
                "Compose 服务 %s 的端口映射无法解析，已跳过: %s（支持 host:container 或 ip:host:container）",
                service_name,
                port_spec,
            )
            continue

        if container_port in bindings:
            logger.warning(
                "Compose 服务 %s 重复映射容器端口 %s，后一条已忽略: %s",
                service_name,
                container_port,
                port_spec,
            )
            continue

        bindings[container_port] = (None, host_port)
        try:
            reserved_ports.append(int(host_port))
        except (TypeError, ValueError):
            pass
    return bindings, reserved_ports


def _iter_compose_start(
    compose_path: str,
    uid,
    max_time: int,
    env: Dict,
    resource_limits: Optional[Dict[str, Any]] = None,
    app_config: AppConfig = None,
    meta: Optional[Dict[str, Any]] = None,
    min_port: Optional[int] = None,
    max_port: Optional[int] = None,
    port_mappings: Optional[List[Tuple[str, int]]] = None,
    traffic_capture: Optional[bool] = None,
    traffic_capture_services: Optional[List[str]] = None,
    streaming: bool = False,
) -> Iterator[Any]:
    """Compose 启动的唯一实现。

    同步入口与 SSE 流式入口都从这里取结果：`streaming=True` 时沿途产出日志行，
    两种情况最后都产出一个 dict（单服务）或 list（多服务）。原来同步/流式各写
    一份，约 130 行逐字重复，改一处忘一处就会让两条链路的回滚行为分叉。

    回滚在这里统一处理：任何异常（含客户端中断 SSE 抛出的 GeneratorExit）都会
    把已创建的容器与项目网络清干净，不留孤儿。
    """
    if app_config is None:
        app_config = default_config

    from services.container.tap import resolve_service_traffic_capture

    containers_to_start: List[Tuple[Any, str]] = []
    created_networks: List[str] = []

    try:
        content, services, compose_warnings, ordered_services = _load_compose_services(compose_path)

        compose_project_id = str(uid)
        client = ensure_client()
        manager = get_container_manager()
        compose_network_map, created_networks = _ensure_compose_networks(
            client=client,
            compose_content=content,
            compose_project_id=compose_project_id,
            app_config=app_config,
        )

        multi_service = len(services) > 1
        flag_warning = _shared_flag_warning(services, env, multi_service)
        if flag_warning:
            logger.warning(flag_warning)
            compose_warnings.append(flag_warning)

        service_limits_by_name = {
            name: _resolve_service_resource_limits(service, name, resource_limits)
            for name, service in ordered_services
        }

        for name, service in ordered_services:
            if multi_service:
                service["container_name"] = str(uuid.uuid4())
            else:
                service["container_name"] = uid
            service["image"] = _resolve_compose_service_image(compose_path, name, service)
            apply_compose_service_env(service, env, multi_service=multi_service, service_name=name)
            service["ports"] = process_service_ports(
                service,
                app_config,
                port_mappings=port_mappings if not multi_service else None,
                min_port=min_port,
                max_port=max_port,
                containers=manager.get_all_containers(),
            )
            service["_compose_project_id"] = compose_project_id
            service["_compose_service_name"] = name
            service["_traffic_capture"] = resolve_service_traffic_capture(
                traffic_capture,
                traffic_capture_services,
                name,
            )

            network_keys = _extract_service_network_keys(service)
            primary_network = compose_network_map.get(network_keys[0]) if network_keys else None
            extra_networks = [compose_network_map[key] for key in network_keys[1:] if key in compose_network_map]
            service["_primary_network"] = primary_network
            service["_extra_networks"] = extra_networks
            service["_resolved_volumes"] = resolve_compose_service_volumes(compose_path, name, service)
            service_limits = service_limits_by_name[name]

            built_image = None
            if service.get("build"):
                build_path, dockerfile = _resolve_and_validate_compose_build(
                    compose_path,
                    service.get("build", "."),
                )
                if streaming:
                    yield f"[{name}] 开始构建镜像..."
                    for line in build_or_get_image_streaming(build_path, service["image"], dockerfile=dockerfile):
                        if line == "__IMAGE_READY__":
                            continue
                        yield f"[{name}] {line}"
                    # 构建产物只存在于本机，不能再被 IMAGE_SOURCE 拼成远端镜像去拉取
                    built_image = client.images.get(service["image"])
                else:
                    logger.info("从 docker-compose 构建镜像，路径: %s", build_path)
                    built_image = build_or_get_image(build_path, service["image"], dockerfile=dockerfile)

            if built_image is not None:
                service["_resolved_image_id"] = built_image.id

            if streaming:
                if built_image is not None:
                    yield f"[{name}] 使用本地构建镜像: {service['image']}"
                else:
                    image_preview = resolve_image_reference(
                        service["image"],
                        getattr(app_config, "IMAGE_SOURCE", None),
                    )
                    yield f"[{name}] 正在检查镜像: {image_preview}"
                    image_stream = ensure_image_available_streaming(
                        service["image"],
                        app_config=app_config,
                        client=client,
                    )
                    while True:
                        try:
                            line = next(image_stream)
                            yield f"[{name}] {line}"
                        except StopIteration as stop:
                            _resolved_image, image_obj = stop.value
                            break
                    service["_resolved_image_id"] = image_obj.id
                yield f"[{name}] 正在创建容器..."
            # 同步路径的远端镜像仍由 create_container_from_service 里的
            # ensure_image_available 处理；本地构建的镜像已写入 _resolved_image_id，
            # 不会再次套用 IMAGE_SOURCE 前缀去远端拉取。

            container = create_container_from_service(
                service,
                app_config,
                resource_limits=service_limits,
                max_time=max_time,
                creation_meta=meta,
            )
            containers_to_start.append((container, name))
            wait_warning = _wait_service_running(container, name, app_config)
            if wait_warning:
                compose_warnings.append(wait_warning)
            if streaming:
                yield f"[{name}] 容器已启动"
                if wait_warning:
                    yield f"[{name}] {wait_warning}"

        for container, service_name in containers_to_start:
            creation_meta = dict(meta or {})
            creation_meta.setdefault("source_path", compose_path)
            creation_meta.setdefault("container_uuid", container.name)
            creation_meta.setdefault("compose_project_id", compose_project_id)
            creation_meta.setdefault("compose_service_name", service_name)
            manager.set_timer(container.id, max_time, container_name=container.name, metadata=creation_meta)

        data = []
        for container, service_name in containers_to_start:
            info = get_container_info(container)
            info.setdefault("compose_project_id", compose_project_id)
            info.setdefault("compose_service", service_name)
            if compose_warnings:
                info["compose_warnings"] = compose_warnings
            data.append(info)

        if streaming:
            yield "所有服务启动完成"
        yield data[0] if len(data) == 1 else data

    except (GeneratorExit, Exception) as exc:
        # GeneratorExit 不是 Exception 的子类：客户端中断 SSE 时走这一支，
        # 不接住的话已创建的 service 容器与项目网络会全部变成孤儿。
        rollback_client = ensure_client()
        manager = get_container_manager()
        for container, _service_name in containers_to_start:
            try:
                manager.remove_container(container.id)
                # 与正常销毁保持一致：清掉到期定时器与生命周期持久化，
                # 否则 lifecycle.json 与到期堆里会留下幽灵条目
                manager.cancel_timer(container.id)
                manager.remove_count(container.id)
                container.remove(force=True)
            except Exception as container_cleanup_err:
                logger.warning(
                    "Compose 回滚容器失败: %s, err=%s",
                    getattr(container, "id", "unknown"),
                    container_cleanup_err,
                )

        if rollback_client:
            for network_name in created_networks:
                try:
                    rollback_client.networks.get(network_name).remove()
                except Exception as network_cleanup_err:
                    logger.warning("Compose 回滚网络失败: %s, err=%s", network_name, network_cleanup_err)

        if isinstance(exc, GeneratorExit):
            # 客户端主动断开不算故障，但要留痕：这次回滚是"用户取消"，不是启动失败
            logger.warning("Compose 启动被客户端中断，已回滚 %d 个容器", len(containers_to_start))
        else:
            logger.exception("Docker Compose启动失败")
        raise


def start_from_compose(
    compose_path: str,
    uid: int,
    max_time: int,
    env: Dict,
    resource_limits: Optional[Dict[str, Any]] = None,
    app_config: AppConfig = None,
    meta: Optional[Dict[str, Any]] = None,
    min_port: Optional[int] = None,
    max_port: Optional[int] = None,
    port_mappings: Optional[List[Tuple[str, int]]] = None,
    traffic_capture: Optional[bool] = None,
    traffic_capture_services: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """从 Docker Compose 启动容器（同步）。"""
    result = None
    # 必须把生成器消费到底：中途 return 会让它停在 yield 上，被 GC 时抛出
    # GeneratorExit，触发回滚把刚创建好的容器全删掉。
    for item in _iter_compose_start(
        compose_path,
        uid,
        max_time,
        env,
        resource_limits=resource_limits,
        app_config=app_config,
        meta=meta,
        min_port=min_port,
        max_port=max_port,
        port_mappings=port_mappings,
        traffic_capture=traffic_capture,
        traffic_capture_services=traffic_capture_services,
    ):
        if isinstance(item, (dict, list)):
            result = item
    if result is None:  # pragma: no cover - 生成器必定产出结果或抛异常
        raise ContainerServiceError("Compose 启动未返回容器信息")
    return result


def _start_from_compose_streaming(
    compose_path: str,
    uid,
    max_time: int,
    env: Dict,
    resource_limits: Optional[Dict[str, Any]] = None,
    app_config: AppConfig = None,
    meta=None,
    min_port: Optional[int] = None,
    max_port: Optional[int] = None,
    port_mappings: Optional[List[Tuple[str, int]]] = None,
    traffic_capture: Optional[bool] = None,
    traffic_capture_services: Optional[List[str]] = None,
):
    """从 Docker Compose 启动容器（流式版本）。"""
    yield from _iter_compose_start(
        compose_path,
        uid,
        max_time,
        env,
        resource_limits=resource_limits,
        app_config=app_config,
        meta=meta,
        min_port=min_port,
        max_port=max_port,
        port_mappings=port_mappings,
        traffic_capture=traffic_capture,
        traffic_capture_services=traffic_capture_services,
        streaming=True,
    )


def create_container_from_service(
    service: Dict,
    app_config: AppConfig = None,
    resource_limits: Optional[Dict[str, Any]] = None,
    max_time: Optional[int] = None,
    creation_meta: Optional[Dict[str, Any]] = None,
):
    """从服务配置创建并启动容器。"""
    if app_config is None:
        app_config = default_config

    client = ensure_client()
    if not client:
        raise DockerConnectionError("Docker客户端不可用")

    image_id = service.get("_resolved_image_id")
    if not image_id:
        _resolved_image, image_obj = ensure_image_available(service["image"], app_config=app_config, client=client)
        image_id = image_obj.id

    container_name = service["container_name"]
    service_name = str(service.get("_compose_service_name") or "")
    cleanup_existing_container(client, container_name)

    port_bindings, reserved_ports = _build_port_bindings(service.get("ports") or [], service_name)

    extra_labels = {
        "moegate.compose_project_id": str(service.get("_compose_project_id") or ""),
        "moegate.compose_service": service_name,
    }
    primary_network = service.get("_primary_network")

    create_kwargs = build_container_create_kwargs(
        image=image_id,
        name=container_name,
        ports=port_bindings,
        command=service.get("command"),
        environment=service.get("environment"),
        extra_labels=extra_labels,
        network=primary_network,
        # docker compose 会把 service 名注册成网络别名；MoeGate 用 SDK 直接建容器，
        # 必须显式补上，否则 compose 里 `web -> api`、`api -> db` 的 service 名解析不到。
        network_aliases=[service_name],
        network_mode=None if primary_network else "bridge",
        resource_limits=resource_limits,
        app_config=app_config,
        ttl_seconds=max_time,
        creation_meta=creation_meta,
        volumes=service.get("_resolved_volumes") or None,
        privileged=service.get("privileged") is True,
        cap_add=_normalize_cap_list(service.get("cap_add")),
        cap_drop=_normalize_cap_list(service.get("cap_drop")),
        traffic_capture=service.get("_traffic_capture"),
    )

    def _connect_extra_networks(container):
        for network_name in service.get("_extra_networks", []):
            try:
                aliases = [service_name] if service_name else None
                client.networks.get(network_name).connect(container, aliases=aliases)
            except Exception as network_err:
                logger.warning("连接额外网络失败: %s, err=%s", network_name, network_err)
        get_container_manager().add_container(container.id, container, consume_reservation=False)

    return launch_container(
        client,
        create_kwargs,
        reserved_ports=reserved_ports,
        create_label="创建 Compose 服务容器",
        start_label="启动 Compose 服务容器",
        on_created=_connect_extra_networks,
    )


def _extract_service_network_keys(service: Dict[str, Any]) -> List[str]:
    """提取服务声明的网络名称列表。"""
    raw_networks = service.get("networks")
    if not raw_networks:
        return []

    if isinstance(raw_networks, list):
        return [str(item) for item in raw_networks if item]

    if isinstance(raw_networks, dict):
        return [str(key) for key in raw_networks.keys()]

    return []
