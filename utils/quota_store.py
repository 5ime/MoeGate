"""跨进程共享容器配额预留（基于 ALLOWED_BASE_DIR 下文件锁）。"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from typing import Any, Dict, Optional, Tuple

from utils.file_lock import exclusive_file_lock

logger = logging.getLogger(__name__)

# 预留 TTL（异常未 release 的兜底）；进程内 pending 共用，避免共享已空本地幽灵占满。
RESERVATION_TTL_SECONDS = 600
# consume 后抬 floor 的窗口：盖住 2s Docker 计数缓存 + list 滞后
_FLOOR_GRACE_SECONDS = 8

_store: Optional["SharedQuotaStore"] = None
_store_base_dir: Optional[str] = None
_store_lock = threading.Lock()


class SharedQuotaStore:
    """在共享 ALLOWED_BASE_DIR 上协调多实例容器名额预留。"""

    def __init__(self, base_dir: str):
        self._dir = os.path.join(os.path.abspath(base_dir), ".moegate")
        self._path = os.path.join(self._dir, "quota_reservations.json")
        self._lock_path = os.path.join(self._dir, "quota.lock")

    def _load_state(self) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, int]]:
        empty_floor = {"value": 0, "expires_at": 0}
        if not os.path.isfile(self._path):
            return {}, empty_floor
        try:
            with open(self._path, "r", encoding="utf-8") as handle:
                raw = json.load(handle)
            if not isinstance(raw, dict):
                return {}, empty_floor
            reservations_raw = raw.get("reservations")
            reservations: Dict[str, Dict[str, Any]] = {}
            if isinstance(reservations_raw, dict):
                reservations = {
                    str(key): value
                    for key, value in reservations_raw.items()
                    if isinstance(value, dict)
                }
            floor_raw = raw.get("managed_floor")
            floor = empty_floor
            if isinstance(floor_raw, dict):
                floor = {
                    "value": int(floor_raw.get("value") or 0),
                    "expires_at": int(floor_raw.get("expires_at") or 0),
                }
            return reservations, floor
        except Exception as exc:
            logger.warning("加载 quota_reservations.json 失败: %s", exc)
            return {}, empty_floor

    def _save_state(
        self,
        reservations: Dict[str, Dict[str, Any]],
        managed_floor: Dict[str, int],
    ) -> None:
        os.makedirs(self._dir, exist_ok=True)
        tmp_path = f"{self._path}.{os.getpid()}.tmp"
        payload = {
            "reservations": reservations,
            "managed_floor": {
                "value": int(managed_floor.get("value") or 0),
                "expires_at": int(managed_floor.get("expires_at") or 0),
            },
        }
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_path, self._path)

    def _prune_reservations(
        self,
        reservations: Dict[str, Dict[str, Any]],
    ) -> Dict[str, Dict[str, Any]]:
        cutoff = int(time.time()) - RESERVATION_TTL_SECONDS
        kept: Dict[str, Dict[str, Any]] = {}
        for reservation_id, entry in reservations.items():
            slots = int(entry.get("slots") or 0)
            created_at = int(entry.get("created_at") or 0)
            if slots <= 0 or created_at < cutoff:
                continue
            kept[reservation_id] = {
                "slots": slots,
                "created_at": created_at,
                "baseline_managed": int(entry.get("baseline_managed") or 0),
            }
        return kept

    def _active_floor(self, managed_floor: Dict[str, int], now: Optional[int] = None) -> int:
        now = int(time.time()) if now is None else now
        if int(managed_floor.get("expires_at") or 0) <= now:
            return 0
        return max(0, int(managed_floor.get("value") or 0))

    def _pending_slots(self, reservations: Dict[str, Dict[str, Any]]) -> int:
        return sum(int(entry.get("slots") or 0) for entry in reservations.values())

    def try_reserve(
        self,
        slots: int,
        max_containers: int,
        managed_count: int,
    ) -> Optional[str]:
        slots = max(1, int(slots))
        with exclusive_file_lock(self._lock_path):
            reservations, managed_floor = self._load_state()
            reservations = self._prune_reservations(reservations)
            now = int(time.time())
            # 对端刚消费预留时 Docker 计数可能滞后；用 floor 抬高有效占用，避免超额。
            # 若本端计数已追上，max(managed, floor)==managed，不会双重扣减。
            effective_managed = max(int(managed_count), self._active_floor(managed_floor, now))
            pending = self._pending_slots(reservations)
            if effective_managed + pending + slots > int(max_containers):
                self._save_state(reservations, managed_floor)
                return None
            reservation_id = str(uuid.uuid4())
            reservations[reservation_id] = {
                "slots": slots,
                "created_at": now,
                "baseline_managed": int(managed_count),
            }
            self._save_state(reservations, managed_floor)
            return reservation_id

    def release(self, reservation_id: str) -> None:
        """创建失败/回滚：只删预留，不抬 floor（容器并未落地）。"""
        self._finish_reservation(reservation_id, raise_floor=False)

    def consume(self, reservation_id: str) -> None:
        """创建落盘：删预留并短抬 managed_floor，堵住对端读到陈旧 Docker 计数的窗口。"""
        self._finish_reservation(reservation_id, raise_floor=True)

    def _finish_reservation(self, reservation_id: str, *, raise_floor: bool) -> None:
        reservation_id = str(reservation_id or "").strip()
        if not reservation_id:
            return
        with exclusive_file_lock(self._lock_path):
            reservations, managed_floor = self._load_state()
            reservations = self._prune_reservations(reservations)
            entry = reservations.pop(reservation_id, None)
            if entry is None:
                self._save_state(reservations, managed_floor)
                return

            if raise_floor:
                now = int(time.time())
                slots = max(0, int(entry.get("slots") or 0))
                baseline = int(entry.get("baseline_managed") or 0)
                # 累加：同 baseline 并发 consume 不能都写成 baseline+slots（会卡在 +1）
                managed_floor = {
                    "value": max(self._active_floor(managed_floor, now), baseline) + slots,
                    "expires_at": now + _FLOOR_GRACE_SECONDS,
                }
            self._save_state(reservations, managed_floor)


def get_shared_quota_store(base_dir: Optional[str] = None) -> SharedQuotaStore:
    """无参/空串 → ``ALLOWED_BASE_DIR``（勿 ``abspath('')``，会落到 cwd）。"""
    global _store, _store_base_dir
    candidate = str(base_dir or "").strip()
    if not candidate:
        from config import config

        candidate = str(getattr(config, "ALLOWED_BASE_DIR", "") or "").strip()
    if not candidate:
        raise ValueError("shared quota store 需要 base_dir 或 ALLOWED_BASE_DIR")
    resolved_base = os.path.abspath(candidate)
    with _store_lock:
        if _store is None or _store_base_dir != resolved_base:
            _store = SharedQuotaStore(resolved_base)
            _store_base_dir = resolved_base
        return _store


def reset_shared_quota_store_for_tests() -> None:
    global _store, _store_base_dir
    with _store_lock:
        _store = None
        _store_base_dir = None
