"""列出 ALLOWED_BASE_DIR 子目录，供创建向导选用。"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import config
from core.exceptions import InvalidPathError
from utils.path_validator import validate_path

_COMPOSE = ("docker-compose.yaml", "docker-compose.yml", "compose.yaml", "compose.yml")
_DOCKERFILE = ("Dockerfile", "dockerfile")
_SKIP = frozenset({".moegate", ".git", "__pycache__", "node_modules", ".venv", "venv"})


def _rel(path: Path, base: Path) -> Optional[str]:
    try:
        rel = str(path.relative_to(base)).replace("\\", "/")
        return "" if rel == "." else rel
    except ValueError:
        return None


def _dir_meta(directory: Path) -> Dict[str, bool]:
    has_compose = False
    has_dockerfile = False
    has_children = False
    try:
        for child in directory.iterdir():
            name = child.name
            if name in _COMPOSE:
                has_compose = True
            elif name in _DOCKERFILE:
                has_dockerfile = True
            if (
                not has_children
                and name not in _SKIP
                and not name.startswith(".")
                and child.is_dir()
            ):
                has_children = True
    except OSError:
        pass
    return {
        "has_compose": has_compose,
        "has_dockerfile": has_dockerfile,
        "deployable": has_compose or has_dockerfile,
        "has_children": has_children,
    }


def _entry(child: Path, resolved: Path, rel: str) -> Dict[str, Any]:
    meta = _dir_meta(resolved)
    return {
        "name": child.name,
        "path": str(resolved),
        "relative_path": rel,
        **meta,
    }


def _crumbs(relative_path: str) -> List[Dict[str, str]]:
    items = [{"name": "根目录", "relative_path": ""}]
    if not relative_path:
        return items
    acc = ""
    for part in relative_path.split("/"):
        if not part:
            continue
        acc = f"{acc}/{part}" if acc else part
        items.append({"name": part, "relative_path": acc})
    return items


def _payload(
    *,
    base: Path,
    current: Path,
    relative_path: str,
    directories: List[Dict[str, Any]],
    query: str = "",
    truncated: bool = False,
) -> Dict[str, Any]:
    meta = _dir_meta(current) if not query else {
        "has_compose": False,
        "has_dockerfile": False,
        "deployable": False,
        "has_children": True,
    }
    return {
        "base_dir": str(base),
        "path": str(current),
        "relative_path": relative_path,
        "crumbs": [] if query else _crumbs(relative_path),
        "query": query,
        "directories": directories,
        "truncated": truncated,
        **meta,
    }


def _search_directories(base: Path, query: str, *, max_entries: int = 50, max_visit: int = 800) -> Dict[str, Any]:
    needle = query.lower()
    entries: List[Dict[str, Any]] = []
    visited = 0
    truncated = False

    for root, dirnames, _filenames in os.walk(base, followlinks=False):
        dirnames[:] = sorted(
            name for name in dirnames if name not in _SKIP and not name.startswith(".")
        )
        current = Path(root)
        for name in list(dirnames):
            visited += 1
            if visited > max_visit or len(entries) >= max_entries:
                truncated = True
                dirnames.clear()
                break
            child = current / name
            try:
                resolved = child.resolve(strict=True)
            except OSError:
                continue
            rel = _rel(resolved, base)
            if rel is None:
                continue
            haystack = f"{name} {rel}".replace("\\", "/").lower()
            if needle not in haystack:
                continue
            entries.append(_entry(child, resolved, rel))
        if truncated:
            break

    entries.sort(key=lambda item: (not item["deployable"], item["relative_path"].lower()))
    return _payload(
        base=base,
        current=base,
        relative_path="",
        directories=entries,
        query=query,
        truncated=truncated,
    )


def list_allowed_directories(relative: str = "", *, query: str = "", max_entries: int = 200) -> Dict[str, Any]:
    base = Path(os.path.realpath(config.ALLOWED_BASE_DIR))
    keyword = str(query or "").strip()
    if keyword:
        return _search_directories(base, keyword, max_entries=min(max_entries, 50))

    raw = str(relative or "").strip()

    if not raw or raw in (".", "/"):
        current = base
    else:
        current = Path(validate_path(raw))
        if not current.is_dir():
            raise InvalidPathError("目标不是目录")

    relative_path = _rel(current, base)
    if relative_path is None:
        raise InvalidPathError("路径不在允许目录内")

    try:
        children = sorted(current.iterdir(), key=lambda p: p.name.lower())
    except OSError as exc:
        raise InvalidPathError("目录不可读") from exc

    entries: List[Dict[str, Any]] = []
    for child in children:
        if len(entries) >= max_entries:
            break
        if not child.is_dir() or child.name in _SKIP or child.name.startswith("."):
            continue
        try:
            resolved = child.resolve(strict=True)
        except OSError:
            continue
        rel = _rel(resolved, base)
        if rel is None:
            continue
        entries.append(_entry(child, resolved, rel))

    return _payload(
        base=base,
        current=current,
        relative_path=relative_path or "",
        directories=entries,
        truncated=len(entries) >= max_entries,
    )
