"""Docker 私有仓库管理服务。"""
from typing import Any, Dict

from core.exceptions import ContainerServiceError, ValidationError
from utils.docker_registry_store import (
    create_registry,
    delete_registry,
    get_registry,
    list_registries,
    update_registry,
)


def list_docker_registries() -> Dict[str, Any]:
    items = list_registries(include_secrets=False)
    return {"registries": items, "total": len(items)}


def get_docker_registry(registry_id: str) -> Dict[str, Any]:
    record = get_registry(registry_id, include_secrets=False)
    if not record:
        raise ContainerServiceError(f"未找到仓库: {registry_id}", 404)
    return {"registry": record}


def create_docker_registry(payload: Dict[str, Any]) -> Dict[str, Any]:
    address = str((payload or {}).get("address") or "").strip()
    if not address:
        raise ValidationError("仓库地址不能为空")
    try:
        record = create_registry(payload or {})
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    return {"registry": record}


def update_docker_registry(registry_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    if not str(registry_id or "").strip():
        raise ValidationError("仓库 ID 不能为空")
    try:
        record = update_registry(registry_id, payload or {})
    except KeyError as exc:
        raise ContainerServiceError(str(exc), 404) from exc
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    return {"registry": record}


def delete_docker_registry(registry_id: str) -> Dict[str, Any]:
    if not str(registry_id or "").strip():
        raise ValidationError("仓库 ID 不能为空")
    ok = delete_registry(registry_id)
    if not ok:
        raise ContainerServiceError(f"未找到仓库: {registry_id}", 404)
    return {"id": registry_id, "deleted": True}
