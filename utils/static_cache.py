"""静态资源响应策略：预压缩优先 + 分级缓存。

构建产物里带 content hash 的文件（`assets/*`）可以永久缓存；入口 HTML 必须
每次回源，否则升级后仍指向旧的 hash。压缩文件在构建阶段生成，运行时只做
一次 stat + read，避免 Flask 在请求线程里压缩 400KB 的 JS。
"""

import mimetypes
import os
from typing import Optional

from flask import Response, request, send_from_directory

_COMPRESSIBLE_EXT = frozenset({
    ".html", ".css", ".js", ".json", ".svg", ".map", ".webmanifest",
})
_ENCODING_CANDIDATES = (("br", ".br"), ("gzip", ".gz"))

IMMUTABLE_CACHE = "public, max-age=31536000, immutable"
NO_CACHE = "no-cache"


def is_hashed_asset(relative_path: str) -> bool:
    """`assets/index-<hash>.js` 这类文件名可安全长期缓存。"""
    normalized = relative_path.replace("\\", "/")
    return normalized.startswith("assets/") and "-" in os.path.basename(normalized)


def cache_control_for(relative_path: str) -> str:
    return IMMUTABLE_CACHE if is_hashed_asset(relative_path) else NO_CACHE


def _accepted_encodings() -> str:
    return str(request.headers.get("Accept-Encoding") or "").lower()


def _pick_precompressed(static_dir: str, relative_path: str) -> Optional[tuple]:
    if os.path.splitext(relative_path)[1].lower() not in _COMPRESSIBLE_EXT:
        return None
    accepted = _accepted_encodings()
    for token, suffix in _ENCODING_CANDIDATES:
        if token not in accepted:
            continue
        candidate = os.path.join(static_dir, f"{relative_path}{suffix}")
        if os.path.isfile(candidate):
            return candidate, token
    return None


def send_static(static_dir: str, relative_path: str):
    """按预压缩命中情况返回静态文件；未命中时退回普通发送。"""
    cache_control = cache_control_for(relative_path)
    picked = _pick_precompressed(static_dir, relative_path)
    if picked is None:
        response = send_from_directory(static_dir, relative_path)
        response.headers["Cache-Control"] = cache_control
        response.headers["Vary"] = "Accept-Encoding"
        return response

    compressed_path, encoding = picked
    mime, _ = mimetypes.guess_type(relative_path)
    try:
        with open(compressed_path, "rb") as handle:
            payload = handle.read()
    except OSError:
        response = send_from_directory(static_dir, relative_path)
        response.headers["Cache-Control"] = cache_control
        return response

    response = Response(payload, mimetype=mime or "application/octet-stream")
    response.headers["Content-Encoding"] = encoding
    response.headers["Cache-Control"] = cache_control
    response.headers["Vary"] = "Accept-Encoding"
    return response
