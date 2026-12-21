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

# 创建中预留最长存活时间（异常路径未 release 时的兜底）
# 进程内 _pending_entries 使用同一 TTL，避免共享文件已清空而本地幽灵占用卡死。
RESERVATION_TTL_SECONDS = 600
_RESERVATION_TTL_SECONDS = RESERVATION_TTL_SECONDS
# 消费后抬高 managed_floor 的窗口：覆盖本机 2s 计数缓存 + Docker list 滞后
_RELEASE_GRACE_SECONDS = 8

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
        now = int(time.time())
        cutoff = now - _RESERVATION_TTL_SECONDS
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
        """结束预留：删除条目并短时抬高 managed_floor，堵住跨实例计数空洞。"""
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

            now = int(time.time())
            expected_min = int(entry.get("baseline_managed") or 0) + int(entry.get("slots") or 0)
            current_floor = self._active_floor(managed_floor, now)
            managed_floor = {
                "value": max(current_floor, expected_min),
                "expires_at": now + _RELEASE_GRACE_SECONDS,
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
