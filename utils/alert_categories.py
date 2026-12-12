"""告警类别：事件类型 → 可勾选订阅类别。"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

ALERT_CATEGORY_DEFS: Tuple[Dict[str, Any], ...] = (
    {
        "id": "container_health",
        "label": "靶机异常",
        "description": "健康检查失败或异常退出",
        "default": True,
    },
    {
        "id": "system_resource",
        "label": "系统资源",
        "description": "磁盘占用超过阈值",
        "default": True,
    },
    {
        "id": "container_lifecycle",
        "label": "容器生命周期",
        "description": "创建与销毁通知",
        "default": False,
    },
)

EVENT_CATEGORY: Dict[str, str] = {
    "container.unhealthy": "container_health",
    "system.disk_high": "system_resource",
    "container.created": "container_lifecycle",
    "container.destroyed": "container_lifecycle",
}

KNOWN_CATEGORY_IDS: Tuple[str, ...] = tuple(item["id"] for item in ALERT_CATEGORY_DEFS)
_KNOWN_SET = frozenset(KNOWN_CATEGORY_IDS)
DEFAULT_ENABLED_CATEGORIES: Tuple[str, ...] = tuple(
    item["id"] for item in ALERT_CATEGORY_DEFS if item.get("default")
)


def catalog() -> List[Dict[str, Any]]:
    return [dict(item) for item in ALERT_CATEGORY_DEFS]


def category_for_event(event_type: str) -> Optional[str]:
    return EVENT_CATEGORY.get(str(event_type or "").strip())


def normalize_enabled_categories(raw: Optional[Iterable[Any]]) -> List[str]:
    """去重、过滤未知 id，并按目录顺序返回。"""
    if raw is None:
        return list(DEFAULT_ENABLED_CATEGORIES)
    selected = {
        str(item).strip()
        for item in raw
        if str(item or "").strip() in _KNOWN_SET
    }
    return [cid for cid in KNOWN_CATEGORY_IDS if cid in selected]
