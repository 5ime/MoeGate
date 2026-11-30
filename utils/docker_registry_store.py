"""私有 Docker 仓库凭证持久化。

存储路径：ALLOWED_BASE_DIR/.moegate/docker_registries.json
密码仅写盘，列表/详情 API 返回脱敏字段。
"""
from __future__ import annotations

import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_FILENAME = "docker_registries.json"
_lock = threading.Lock()
_cache: Optional[List[Dict[str, Any]]] = None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _base_dir() -> Path:
    from config import config

    base = str(getattr(config, "ALLOWED_BASE_DIR", "") or "").strip()
    if base:
        return Path(base)
    # 与 credentials 回退路径保持一致
    src_root = Path(__file__).resolve().parent.parent
    return src_root / ".moegate-data"


def _store_path() -> Path:
    return _base_dir() / ".moegate" / _FILENAME


def _normalize_address(address: str) -> str:
    text = str(address or "").strip()
    if text.startswith("https://"):
        text = text[len("https://"):]
    elif text.startswith("http://"):
        text = text[len("http://"):]
    return text.rstrip("/")


def _mask_password(password: str) -> str:
    text = str(password or "")
    if not text:
        return ""
    if len(text) <= 4:
        return "*" * len(text)
    return f"{text[:2]}{'*' * min(len(text) - 4, 8)}{text[-2:]}"


def _public_record(record: Dict[str, Any]) -> Dict[str, Any]:
    password = str(record.get("password") or "")
    return {
        "id": str(record.get("id") or ""),
        "address": str(record.get("address") or ""),
        "name": str(record.get("name") or ""),
        "username": str(record.get("username") or ""),
        "password_set": bool(password),
        "password_masked": _mask_password(password) if password else "",
        "namespace": str(record.get("namespace") or ""),
        "remark": str(record.get("remark") or ""),
        "created_at": str(record.get("created_at") or ""),
        "updated_at": str(record.get("updated_at") or ""),
        "image_prefix": _build_image_prefix(record),
    }


def _build_image_prefix(record: Dict[str, Any]) -> str:
    address = _normalize_address(str(record.get("address") or ""))
    namespace = str(record.get("namespace") or "").strip().strip("/")
    if address and namespace:
        return f"{address}/{namespace}"
    return address


def _load_raw() -> List[Dict[str, Any]]:
    global _cache
    with _lock:
        if _cache is not None:
            return [dict(item) for item in _cache]

        path = _store_path()
        if not path.is_file():
            _cache = []
            return []

        try:
            with path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("读取 Docker 仓库凭证失败 (%s): %s", path, exc)
            _cache = []
            return []

        items = data.get("registries") if isinstance(data, dict) else data
        if not isinstance(items, list):
            items = []

        normalized: List[Dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            record_id = str(item.get("id") or "").strip() or str(uuid.uuid4())
            normalized.append(
                {
                    "id": record_id,
                    "address": _normalize_address(str(item.get("address") or "")),
                    "name": str(item.get("name") or "").strip(),
                    "username": str(item.get("username") or "").strip(),
                    "password": str(item.get("password") or ""),
                    "namespace": str(item.get("namespace") or "").strip().strip("/"),
                    "remark": str(item.get("remark") or "").strip(),
                    "created_at": str(item.get("created_at") or _now_iso()),
                    "updated_at": str(item.get("updated_at") or _now_iso()),
                }
            )
        _cache = normalized
        return [dict(item) for item in normalized]


def _save_raw(records: List[Dict[str, Any]]) -> None:
    global _cache
    with _lock:
        path = _store_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at": _now_iso(),
            "registries": records,
        }
        tmp = path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        _cache = [dict(item) for item in records]


def list_registries(*, include_secrets: bool = False) -> List[Dict[str, Any]]:
    records = _load_raw()
    if include_secrets:
        return records
    return [_public_record(item) for item in records]


def get_registry(registry_id: str, *, include_secrets: bool = False) -> Optional[Dict[str, Any]]:
    target = str(registry_id or "").strip()
    if not target:
        return None
    for item in _load_raw():
        if item.get("id") == target:
            return dict(item) if include_secrets else _public_record(item)
    return None


def create_registry(payload: Dict[str, Any]) -> Dict[str, Any]:
    address = _normalize_address(str(payload.get("address") or ""))
    if not address:
        raise ValueError("仓库地址不能为空")

    records = _load_raw()
    now = _now_iso()
    record = {
        "id": str(uuid.uuid4()),
        "address": address,
        "name": str(payload.get("name") or "").strip(),
        "username": str(payload.get("username") or "").strip(),
        "password": str(payload.get("password") or ""),
        "namespace": str(payload.get("namespace") or "").strip().strip("/"),
        "remark": str(payload.get("remark") or "").strip(),
        "created_at": now,
        "updated_at": now,
    }
    records.append(record)
    _save_raw(records)
    return _public_record(record)


def update_registry(registry_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    target = str(registry_id or "").strip()
    if not target:
        raise ValueError("仓库 ID 不能为空")

    records = _load_raw()
    for index, item in enumerate(records):
        if item.get("id") != target:
            continue

        updated = dict(item)
        if "address" in payload:
            address = _normalize_address(str(payload.get("address") or ""))
            if not address:
                raise ValueError("仓库地址不能为空")
            updated["address"] = address
        if "name" in payload:
            updated["name"] = str(payload.get("name") or "").strip()
        if "username" in payload:
            updated["username"] = str(payload.get("username") or "").strip()
        if "password" in payload:
            # 空字符串表示保留原密码；显式清除需传 password_clear=true
            password = payload.get("password")
            if password is not None and str(password) != "":
                updated["password"] = str(password)
        if payload.get("password_clear") is True:
            updated["password"] = ""
        if "namespace" in payload:
            updated["namespace"] = str(payload.get("namespace") or "").strip().strip("/")
        if "remark" in payload:
            updated["remark"] = str(payload.get("remark") or "").strip()
        updated["updated_at"] = _now_iso()
        records[index] = updated
        _save_raw(records)
        return _public_record(updated)

    raise KeyError(f"未找到仓库: {target}")


def delete_registry(registry_id: str) -> bool:
    target = str(registry_id or "").strip()
    if not target:
        return False
    records = _load_raw()
    next_records = [item for item in records if item.get("id") != target]
    if len(next_records) == len(records):
        return False
    _save_raw(next_records)
    return True


def find_auth_config_for_image(image_ref: str) -> Optional[Dict[str, str]]:
    """按镜像引用匹配仓库凭证，返回 docker SDK auth_config。"""
    image = str(image_ref or "").strip()
    if not image:
        return None

    # 去掉 tag/digest 后再取 host
    repo = image.split("@", 1)[0]
    if "/" in repo:
        first = repo.split("/", 1)[0]
        # nginx:latest 这类没有 registry host
        host_candidate = first.split(":", 1)[0]
        has_registry = ("." in host_candidate or host_candidate == "localhost")
        registry_host = host_candidate if has_registry else ""
    else:
        registry_host = ""

    if not registry_host:
        return None

    for item in _load_raw():
        address = _normalize_address(str(item.get("address") or ""))
        if not address:
            continue
        address_host = address.split("/", 1)[0]
        if address_host != registry_host and not image.startswith(f"{address}/") and not image.startswith(f"{address_host}/"):
            continue
        username = str(item.get("username") or "").strip()
        password = str(item.get("password") or "")
        if not username:
            continue
        return {"username": username, "password": password}
    return None


def reset_cache_for_tests() -> None:
    global _cache
    with _lock:
        _cache = None
