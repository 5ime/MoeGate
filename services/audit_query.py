"""审计日志查询：从 ``AUDIT_LOG_FILE`` 尾部读取结构化行。"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from config import config
from core.exceptions import ValidationError


def _parse_line(line: str) -> Optional[Dict[str, Any]]:
    text = line.strip()
    if not text:
        return None
    try:
        payload = json.loads(text)
        if isinstance(payload, dict):
            return payload
    except json.JSONDecodeError:
        pass
    return {"message": text}


def _empty(*, configured: bool, path: Optional[str], message: str) -> Dict[str, Any]:
    return {
        "configured": configured,
        "path": path,
        "total": 0,
        "events": [],
        "message": message,
    }


def query_audit_events(*, limit: int = 100, contains: Optional[str] = None) -> Dict[str, Any]:
    """读取最近若干条审计事件；未配置 ``AUDIT_LOG_FILE`` 时返回空结果。"""
    try:
        limit = int(limit)
    except (TypeError, ValueError) as exc:
        raise ValidationError("limit 必须为正整数") from exc
    if limit < 1 or limit > 1000:
        raise ValidationError("limit 须在 1-1000 之间")

    audit_file = str(getattr(config, "AUDIT_LOG_FILE", None) or "").strip()
    if not audit_file:
        return _empty(
            configured=False,
            path=None,
            message="未配置 AUDIT_LOG_FILE，审计写入应用日志，请用外部采集或设置独立落盘后再查询",
        )
    if not os.path.isfile(audit_file):
        return _empty(configured=True, path=audit_file, message="审计文件尚不存在")

    read_bytes = min(max(limit * 2048, 64 * 1024), 2 * 1024 * 1024)
    try:
        with open(audit_file, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            handle.seek(max(0, size - read_bytes), os.SEEK_SET)
            raw = handle.read().decode("utf-8", errors="replace")
    except OSError as exc:
        raise ValidationError(f"读取审计文件失败: {exc}") from exc

    lines = [line for line in raw.splitlines() if line.strip()]
    if size > read_bytes and lines:
        lines = lines[1:]  # 可能截断了首行

    needle = str(contains or "").strip().lower()
    events: List[Dict[str, Any]] = []
    for line in reversed(lines):
        item = _parse_line(line)
        if item is None:
            continue
        if needle and needle not in json.dumps(item, ensure_ascii=False).lower():
            continue
        events.append(item)
        if len(events) >= limit:
            break

    return {
        "configured": True,
        "path": audit_file,
        "total": len(events),
        "events": events,
        "message": None,
    }
