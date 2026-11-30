"""一次性登录票：签发后经 URL 携带，兑换为 Session Cookie。"""
from __future__ import annotations

import secrets
import threading
import time
from typing import Dict, Optional, Tuple

DEFAULT_TTL_SEC = 60
MAX_TTL_SEC = 300

_lock = threading.Lock()
_tickets: Dict[str, float] = {}


def _clamp_ttl(requested: Optional[int] = None) -> int:
    if requested is None:
        return DEFAULT_TTL_SEC
    try:
        return max(5, min(int(requested), MAX_TTL_SEC))
    except (TypeError, ValueError):
        return DEFAULT_TTL_SEC


def _prune(now: float) -> None:
    expired = [k for k, exp in _tickets.items() if exp <= now]
    for key in expired:
        del _tickets[key]


def create_login_ticket(ttl_sec: Optional[int] = None) -> Tuple[str, int]:
    ttl = _clamp_ttl(ttl_sec)
    ticket = secrets.token_urlsafe(32)
    with _lock:
        _prune(time.time())
        _tickets[ticket] = time.time() + ttl
    return ticket, ttl


def consume_login_ticket(ticket: str) -> bool:
    value = str(ticket or "").strip()
    if not value:
        return False
    now = time.time()
    with _lock:
        _prune(now)
        expires_at = _tickets.pop(value, None)
    return bool(expires_at and expires_at > now)


def build_login_url(panel_base: str, ticket: str) -> str:
    base = str(panel_base or "").strip().rstrip("/")
    suffix = f"/?ticket={ticket}"
    return f"{base}{suffix}" if base else suffix
