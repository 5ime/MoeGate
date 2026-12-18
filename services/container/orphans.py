"""孤儿靶机治理：无 ``moegate.owner`` 的受管容器。

Docker labels 创建后不可变，认领写入 ``ownership.json``；强制清理走既有异步销毁。
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from core import metrics
from core.exceptions import ContainerNotFoundError, ValidationError
from infra.docker import ensure_client
from middleware import identity
from utils.ownership_store import claim_owner, clear_owner_override, get_owner_override, resolve_owner

logger = logging.getLogger(__name__)

_OWNER_RE = re.compile(r"^[A-Za-z0-9_.@:-]{1,64}/[A-Za-z0-9_.@:-]{1,64}$")


def _labels_of(container) -> Dict[str, str]:
    return ((getattr(container, "attrs", None) or {}).get("Config") or {}).get("Labels") or {}


def _is_orphan(container) -> bool:
    labels = _labels_of(container)
    if str(labels.get("moegate.managed") or "").lower() != "true":
        return False
    return not bool(resolve_owner(container.id, labels.get("moegate.owner")))


def _require_admin() -> None:
    if identity.scope_active():
        raise ValidationError("仅管理员可列出或强制清理孤儿靶机")


def _list_orphan_containers() -> List[Any]:
    client = ensure_client()
    if not client:
        return []
    managed = client.containers.list(
        all=True,
        filters={"label": "moegate.managed=true"},
        ignore_removed=True,
    )
    return [container for container in managed if _is_orphan(container)]


def list_orphans() -> Dict[str, Any]:
    """列出当前无归属的受管容器（管理员）。"""
    _require_admin()
    items = []
    for container in _list_orphan_containers():
        labels = _labels_of(container)
        items.append({
            "id": container.id,
            "name": container.name,
            "status": getattr(container, "status", "unknown"),
            "compose_project_id": labels.get("moegate.compose_project_id"),
            "compose_service": labels.get("moegate.compose_service"),
        })
    return {"total": len(items), "containers": items}


def claim_orphan(container_id: str, owner: Optional[str] = None) -> Dict[str, Any]:
    """认领孤儿靶机。

    - scoped：只能认领给自己
    - 管理员：可指定 ``realm/user``，缺省用当前身份
    """
    cid = str(container_id or "").strip()
    if not cid:
        raise ValidationError("container_id 不能为空")

    client = ensure_client()
    if not client:
        raise ContainerNotFoundError(cid)

    try:
        container = client.containers.get(cid)
    except Exception as exc:
        raise ContainerNotFoundError(cid) from exc

    labels = _labels_of(container)
    if str(labels.get("moegate.managed") or "").lower() != "true":
        raise ContainerNotFoundError(cid)
    if str(labels.get("moegate.owner") or "").strip():
        raise ValidationError("该容器已有 moegate.owner 标签，无法认领")

    existing = get_owner_override(container.id)
    caller = identity.current()

    if identity.scope_active():
        target_owner = caller.label_value
        if existing and existing != target_owner:
            raise ContainerNotFoundError(cid)
    else:
        target_owner = str(owner or "").strip() or caller.label_value
        if not _OWNER_RE.match(target_owner):
            raise ValidationError("owner 须为 realm/user 形式")

    claim_owner(container.id, target_owner)
    metrics.inc("moegate_orphan_claim_total")
    logger.info("孤儿靶机已认领: container=%s owner=%s", container.id[:12], target_owner)
    return {
        "container_id": container.id,
        "container_name": container.name,
        "owner": target_owner,
        "via": "ownership_overlay",
    }


def destroy_orphans(*, delete_image: bool = False, limit: int = 50) -> Dict[str, Any]:
    """强制清理孤儿靶机（管理员）。"""
    _require_admin()
    from utils.destroy import submit_destroy_task

    containers = _list_orphan_containers()
    if limit > 0:
        containers = containers[: int(limit)]

    tasks = []
    for container in containers:
        tasks.append(submit_destroy_task(container.id, delete_image=bool(delete_image)))
        clear_owner_override(container.id)

    return {"total": len(tasks), "destroy_tasks": tasks}
