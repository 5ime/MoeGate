"""运行态设置存储：API 可变字段写入同一 config 对象。

默认落盘 ``ALLOWED_BASE_DIR/.moegate/runtime_settings.json``，启动时
``restore_persisted()`` 恢复；多 worker 通过该文件共享。

所有读写经 ``_store_lock`` 串行，避免并发 ``set`` 整文件覆盖丢字段；
批量变更请用 ``set_many``（一次落盘）。
"""

from __future__ import annotations

import threading
from typing import Any, Dict, FrozenSet, Mapping, Optional

from config import config
from services.runtime_store_backend import create_runtime_backend

RUNTIME_FIELDS: FrozenSet[str] = frozenset({
    "IMAGE_SOURCE",
    "ALLOW_BUILD_IMAGE_REUSE",
    "WEBUI_API_BASE",
    "WEBUI_POLL_INTERVAL_SEC",
    "MAX_CONTAINERS",
    "MAX_RENEW_TIMES",
    "MAX_TIME",
    "MIN_PORT",
    "MAX_PORT",
    "CONTAINER_MEMORY_LIMIT",
    "CONTAINER_CPU_LIMIT",
    "CONTAINER_CPU_SHARES",
    "COMPOSE_MANAGED_SUBNET_POOL",
    "COMPOSE_MANAGED_SUBNET_PREFIX",
    "ALERT_WEBHOOK_URL",
    "ALERT_WEBHOOK_TIMEOUT",
    "ALERT_ENABLED_CATEGORIES",
    "ENABLE_FRP",
    "FRP_SERVER_ADDR",
    "FRP_SERVER_PORT",
    "FRP_VHOST_HTTP_PORT",
    "FRP_ADMIN_IP",
    "FRP_ADMIN_PORT",
    "FRP_ADMIN_USER",
    "FRP_ADMIN_PASSWORD",
    "FRP_USE_DOMAIN",
    "FRP_DOMAIN_SUFFIX",
    "FRP_ADMIN_ADDR",
    "API_ALLOWED_IPS",
    "ENABLE_TRAFFIC_CAPTURE",
    "TRAFFIC_CAPTURE_DEFAULT",
    "TRAFFIC_CAPTURE_RETENTION_HOURS",
    "TRAFFIC_CAPTURE_QUOTA_MB",
    "TRAFFIC_CAPTURE_FILTER",
    "TRAFFIC_CAPTURE_ROTATE_MB",
    "TRAFFIC_CAPTURE_MAX_FILES",
    "COMPOSE_POLICY",
    "COMPOSE_UNSUPPORTED",
    "COMPOSE_DEPENDENCY_WAIT_SEC",
    "RATE_LIMIT_PER_MIN",
    "AUTH_FAILURE_LIMIT_PER_MIN",
    "API_SESSION_TTL_SEC",
})

_boot_snapshot: Optional[Dict[str, Any]] = None
_backend = None
_store_lock = threading.RLock()


def _get_backend():
    global _backend
    if _backend is None:
        _backend = create_runtime_backend(
            persist=bool(config.RUNTIME_STORE_PERSIST),
            allowed_fields=RUNTIME_FIELDS,
            base_dir=getattr(config, "ALLOWED_BASE_DIR", None),
        )
    return _backend


def _capture_current_values() -> Dict[str, Any]:
    return {name: getattr(config, name) for name in RUNTIME_FIELDS}


def _refresh_derived_fields(changed: Mapping[str, Any]) -> None:
    if "API_ALLOWED_IPS" in changed:
        config.refresh_api_allowed_networks()


def _apply_values(values: Mapping[str, Any]) -> None:
    for name, value in values.items():
        if name in RUNTIME_FIELDS:
            setattr(config, name, value)
    _refresh_derived_fields(values)


def _reload_from_backend_unlocked() -> None:
    updates = _get_backend().reload_if_changed()
    if updates:
        _apply_values(updates)


def capture_boot_snapshot() -> Dict[str, Any]:
    """记录启动时运行态字段快照（环境变量值），供配额上限对比。"""
    global _boot_snapshot
    with _store_lock:
        _boot_snapshot = _capture_current_values()
        return dict(_boot_snapshot)


def get_boot_snapshot() -> Dict[str, Any]:
    with _store_lock:
        global _boot_snapshot
        if _boot_snapshot is None:
            _boot_snapshot = _capture_current_values()
        return dict(_boot_snapshot)


def reload_from_backend() -> None:
    """从后端重载运行态字段到 config（文件后端在 mtime 变化时生效）。"""
    with _store_lock:
        _reload_from_backend_unlocked()


def restore_persisted() -> Dict[str, Any]:
    """启动时从落盘恢复；无文件则保持环境变量值。"""
    with _store_lock:
        values = _get_backend().load()
        if values:
            _apply_values(values)
        return dict(values or {})


def get(name: str) -> Any:
    if name not in RUNTIME_FIELDS:
        raise KeyError(f"{name} 不是运行态可变字段")
    with _store_lock:
        _reload_from_backend_unlocked()
        return getattr(config, name)


def get_all() -> Dict[str, Any]:
    with _store_lock:
        _reload_from_backend_unlocked()
        return _capture_current_values()


def set_many(values: Mapping[str, Any]) -> None:
    """原子批量更新：先全部写入 config，再整文件落盘一次。"""
    if not values:
        return
    unknown = [name for name in values if name not in RUNTIME_FIELDS]
    if unknown:
        raise KeyError(f"{unknown[0]} 不是运行态可变字段")
    with _store_lock:
        _apply_values(values)
        _get_backend().save(_capture_current_values())


def set(name: str, value: Any) -> None:
    set_many({name: value})


def reset_session() -> None:
    """将共享后端对齐到启动快照（测试或显式回滚时使用）。"""
    with _store_lock:
        global _boot_snapshot
        if _boot_snapshot is None:
            _boot_snapshot = _capture_current_values()
        values = dict(_boot_snapshot)
        _apply_values(values)
        _get_backend().save(values)


capture_boot_snapshot()
