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


def _markers(directory: Path) -> Dict[str, bool]:
    try:
        names = {p.name for p in directory.iterdir()}
    except OSError:
        names = set()
    return {
        "has_compose": any(n in names for n in _COMPOSE),
        "has_dockerfile": any(n in names for n in _DOCKERFILE),
    }


def _entry(child: Path, resolved: Path, rel: str) -> Dict[str, Any]:
    markers = _markers(resolved)
    return {
        "name": child.name,
        "path": str(resolved),
        "relative_path": rel,
        **markers,
        "deployable": markers["has_compose"] or markers["has_dockerfile"],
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
    return {
        "base_dir": str(base),
        "path": str(base),
        "relative_path": "",
        "parent_relative_path": None,
        "query": query,
        "directories": entries,
        "truncated": truncated,
    }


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

    return {
        "base_dir": str(base),
        "path": str(current),
        "relative_path": relative_path,
        "parent_relative_path": (_rel(current.parent, base) if relative_path else None),
        "query": "",
        "directories": entries,
        "truncated": len(entries) >= max_entries,
    }
