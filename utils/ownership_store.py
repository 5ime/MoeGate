"""容器归属覆盖：Docker labels 创建后不可变，孤儿认领写到侧车映射。

仅当容器**没有** ``moegate.owner`` 标签时，``resolve_owner`` 才读本文件；
已有标签的容器仍以标签为准，避免覆盖正式归属。
"""

from __future__ import annotations

import json
import logging
import os
import threading
from typing import Dict, Optional

from utils.atomic_json import write_json_atomic

logger = logging.getLogger(__name__)

_STORE_LOCK = threading.Lock()
_STORES: Dict[str, "OwnershipStore"] = {}


class OwnershipStore:
    def __init__(self, base_dir: str):
        self._path = os.path.join(str(base_dir or "."), ".moegate", "ownership.json")
        self._lock = threading.Lock()
        self._data: Optional[Dict[str, str]] = None

    def _ensure_loaded(self) -> None:
        if self._data is not None:
            return
        self._data = {}
        if not os.path.isfile(self._path):
            return
        try:
            with open(self._path, "r", encoding="utf-8") as handle:
                raw = json.load(handle)
            owners = raw.get("owners") if isinstance(raw, dict) else None
            if isinstance(owners, dict):
                self._data = {
                    str(key): str(value)
                    for key, value in owners.items()
                    if str(key).strip() and str(value).strip()
                }
        except Exception as exc:
            logger.warning("加载 ownership.json 失败: %s", exc)
            self._data = {}

    def _save(self) -> None:
        try:
            os.makedirs(os.path.dirname(self._path), exist_ok=True)
            write_json_atomic(self._path, {"owners": self._data or {}})
        except Exception as exc:
            logger.warning("保存 ownership.json 失败: %s", exc)

    def get(self, container_id: str) -> Optional[str]:
        cid = str(container_id or "").strip()
        if not cid:
            return None
        with self._lock:
            self._ensure_loaded()
            value = (self._data or {}).get(cid)
            return str(value) if value else None

    def set(self, container_id: str, owner: str) -> None:
        cid = str(container_id or "").strip()
        owner_label = str(owner or "").strip()
        if not cid or not owner_label:
            raise ValueError("container_id 与 owner 不能为空")
        with self._lock:
            self._ensure_loaded()
            assert self._data is not None
            self._data[cid] = owner_label
            self._save()

    def remove(self, container_id: str) -> None:
        cid = str(container_id or "").strip()
        if not cid:
            return
        with self._lock:
            self._ensure_loaded()
            assert self._data is not None
            if cid in self._data:
                self._data.pop(cid, None)
                self._save()


def get_ownership_store(base_dir: Optional[str] = None) -> OwnershipStore:
    from config import config

    root = str(base_dir or getattr(config, "ALLOWED_BASE_DIR", None) or ".")
    with _STORE_LOCK:
        store = _STORES.get(root)
        if store is None:
            store = OwnershipStore(root)
            _STORES[root] = store
        return store


def get_owner_override(container_id: str) -> Optional[str]:
    return get_ownership_store().get(container_id)


def claim_owner(container_id: str, owner: str) -> None:
    get_ownership_store().set(container_id, owner)


def clear_owner_override(container_id: str) -> None:
    get_ownership_store().remove(container_id)


def resolve_owner(container_id: str, label_owner: Optional[str]) -> Optional[str]:
    """标签优先；无标签时回退认领覆盖。"""
    label = str(label_owner or "").strip()
    if label:
        return label
    return get_owner_override(container_id)
