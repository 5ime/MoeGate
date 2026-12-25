"""容器管理器 - 封装容器生命周期和状态管理。"""

import heapq
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional, Set

from docker.models.containers import Container

from config import config
from core.exceptions import MaxRenewTimesExceededError
from utils.lifecycle_store import LifecycleStore
from utils.quota_store import RESERVATION_TTL_SECONDS

logger = logging.getLogger(__name__)

EXPIRES_AT_LABEL = "moegate.expires_at"
RENEW_COUNT_LABEL = "moegate.renew_count"
RESERVED_ID_PREFIX = "__reserved_"
_quota_thread_local = threading.local()
# 与共享配额文件预留同一 TTL：漏 release/consume 时最多卡到过期，不会永久占满。
_PENDING_TTL_SECONDS = RESERVATION_TTL_SECONDS

# 到期销毁的执行池：销毁涉及 Docker stop/remove，不能在调度线程里同步跑，
# 否则一次慢删除会卡住后续所有容器的到期处理。
_expiry_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="moegate-expiry")

# 调度线程没有待处理项时的唤醒间隔：纯粹兜底，正常靠 set() 唤醒
_IDLE_WAIT_SEC = 1.0


def _report_unhealthy(container: Container) -> None:
    """reconcile 顺手检查靶机自身的健康状态。

    容器 `restart_policy=no` 且平台不读 healthcheck，靶机崩了就是一条静默的
    故障：学生打不开，平台侧毫无记录。这里只做"发现并告警"，不自动重启——
    重启涉及重新注入 flag、重建取证 sidecar，属于语义决策，不该由巡检悄悄做。
    """
    try:
        state = (container.attrs or {}).get("State") or {}
        health = str((state.get("Health") or {}).get("Status") or "").lower()
        status = str(state.get("Status") or getattr(container, "status", "") or "").lower()
        exit_code = state.get("ExitCode")

        unhealthy = health == "unhealthy" or (
            status in {"exited", "dead"} and exit_code not in (None, 0)
        )
        if not unhealthy:
            return

        from utils.notify import notify_container_unhealthy

        labels = ((container.attrs or {}).get("Config") or {}).get("Labels") or {}
        notify_container_unhealthy(
            str(container.id),
            str(getattr(container, "name", "") or ""),
            health=health,
            exit_code=None if exit_code is None else int(exit_code),
            owner=str(labels.get("moegate.owner") or ""),
        )
    except Exception as exc:  # pragma: no cover - 巡检不能因为告警失败而中断
        logger.debug("检查容器健康状态失败: %s", exc)


class ContainerManager:
    """容器管理器：缓存容器对象、管理到期销毁与续期。"""

    # Docker 侧受管容器数量的缓存有效期（秒）
    _MANAGED_COUNT_TTL_SEC = 2.0
    _managed_count_cache: Dict[str, float] = {"at": 0.0, "value": 0}
    _managed_count_lock = threading.Lock()

    def __init__(self):
        self._containers: Dict[str, Container] = {}
        # 到期时间最小堆：(expires_at, seq, container_id)，由单个调度线程消费
        self._expiry_heap: List[Any] = []
        self._expiry_seq = 0
        # 调度线程：原来每次注册/续期都 cancel 一个 Timer 再新建一个，
        # 一次 compose 建 6 台就是 6 次线程创建销毁。现在全进程只有一条调度线程，
        # 靠 Event 计算下一个到期点，线程数与容器数彻底无关。
        self._wake = threading.Event()
        self._scheduler_thread: Optional[threading.Thread] = None
        self._scheduler_running = False
        self._scheduler_lock = threading.Lock()
        self._counts: Dict[str, int] = {}
        self._expires_at: Dict[str, int] = {}
        self._lifecycle_store = LifecycleStore(config.ALLOWED_BASE_DIR)
        self._containers_lock = threading.Lock()
        self._timers_lock = threading.Lock()
        # _counts 与 _expires_at 同属生命周期元数据，必须共用一把锁：
        # 续期会同时改这两者，分开加锁会出现"计数已 +1、到期时间还是旧的"的中间态。
        self._lifecycle_lock = threading.RLock()
        self._destroy_callbacks: List[Callable[[str], None]] = []
        # 进程内创建中预留：{pending_id: {"slots": int, "created_at": float}}
        # 有 TTL；不能只靠计数——漏释放时共享文件会过期清空，幽灵 pending 会一直挡创建。
        self._pending_entries: Dict[str, Dict[str, Any]] = {}
        self._reconcile_thread: Optional[threading.Thread] = None
        self._reconcile_running = False
        self._reconcile_stop = threading.Event()
        self._reconcile_lock = threading.Lock()

    def register_destroy_callback(self, callback: Callable[[str], None]):
        """注册销毁回调（参数为 container_id）。"""
        self._destroy_callbacks.append(callback)

    @staticmethod
    def is_reserved_id(container_id: str) -> bool:
        return str(container_id).startswith(RESERVED_ID_PREFIX)

    def _real_container_count(self) -> int:
        return sum(1 for value in self._containers.values() if value is not None)

    def get_active_count(self) -> int:
        """返回当前真实容器数量（不含预留占位）。"""
        with self._containers_lock:
            return self._real_container_count()

    def get_quota_snapshot(self) -> Dict[str, Any]:
        """用量拆分（docker / local / pending）；排查虚高 100/100 时看 pending。"""
        with self._containers_lock:
            managed = self._docker_managed_count()
            local = self._real_container_count()
            pending = self._pending_slots_locked()
            active = max(local, managed, 0)
            return {
                "docker_managed": managed,
                "local_cached": local,
                "pending": pending,
                "active": active,
                "usage": active + pending,
            }

    def get_usage_count(self) -> int:
        return int(self.get_quota_snapshot()["usage"])

    def reap_stale_thread_reservations(self) -> None:
        """创建入口调用：回收本线程上一请求漏释放的预留（勿放入 check_and_reserve）。"""
        pending_n = len(getattr(_quota_thread_local, "pending_ids", None) or [])
        shared_n = len(getattr(_quota_thread_local, "reservation_ids", None) or [])
        if not pending_n and not shared_n:
            return
        logger.warning("回收线程残留配额预留 pending=%s shared=%s", pending_n, shared_n)
        while getattr(_quota_thread_local, "reservation_ids", None):
            self._finish_shared_quota(consume=False)
        while getattr(_quota_thread_local, "pending_ids", None):
            self._release_local_pending(slots=1)
        self.invalidate_managed_count_cache()

    def _prune_pending_locked(self) -> int:
        """丢弃过期的进程内预留；调用方必须已持有 `_containers_lock`。"""
        now = time.time()
        cutoff = now - _PENDING_TTL_SECONDS
        expired = [
            pending_id
            for pending_id, entry in self._pending_entries.items()
            if float(entry.get("created_at") or 0) < cutoff
        ]
        freed = 0
        for pending_id in expired:
            entry = self._pending_entries.pop(pending_id, None) or {}
            freed += max(0, int(entry.get("slots") or 0))
        if freed:
            logger.warning(
                "回收过期进程内配额预留 %s slots（TTL=%ss）",
                freed,
                _PENDING_TTL_SECONDS,
            )
        return freed

    def _pending_slots_locked(self) -> int:
        """当前有效的进程内预留 slots；调用方必须已持有 `_containers_lock`。"""
        self._prune_pending_locked()
        return sum(max(0, int(entry.get("slots") or 0)) for entry in self._pending_entries.values())

    def _drop_pending_slots_locked(self, slots: int) -> None:
        """按 FIFO 扣减预留（无 thread-local 条目时的兜底）；调用方已持锁。"""
        remaining = max(0, int(slots))
        if remaining <= 0:
            return
        self._prune_pending_locked()
        for pending_id in list(self._pending_entries.keys()):
            if remaining <= 0:
                break
            entry = self._pending_entries.get(pending_id) or {}
            entry_slots = max(0, int(entry.get("slots") or 0))
            if entry_slots <= remaining:
                self._pending_entries.pop(pending_id, None)
                remaining -= entry_slots
            else:
                entry["slots"] = entry_slots - remaining
                remaining = 0

    @staticmethod
    def _tls_pop(attr: str) -> Optional[str]:
        items = getattr(_quota_thread_local, attr, None)
        if not items:
            return None
        value = items.pop()
        if not items:
            delattr(_quota_thread_local, attr)
        return value

    @staticmethod
    def _tls_push(attr: str, value: str) -> None:
        items = getattr(_quota_thread_local, attr, None)
        if items is None:
            items = []
            setattr(_quota_thread_local, attr, items)
        items.append(value)

    def _release_local_pending(self, slots: int = 1) -> None:
        """结束本次创建对应的进程内预留（consume / release 共用）。"""
        pending_id = self._tls_pop("pending_ids")
        with self._containers_lock:
            self._prune_pending_locked()
            if pending_id and pending_id in self._pending_entries:
                self._pending_entries.pop(pending_id, None)
            else:
                self._drop_pending_slots_locked(slots)

    @classmethod
    def _docker_managed_count(cls) -> int:
        """查询 Docker 侧受管容器数量（带短 TTL 缓存）。

        每次创建容器都全量 list 一遍会明显放大并发开销，短 TTL 内复用结果即可：
        本进程新建的部分由进程内 pending 覆盖，跨进程由共享配额文件锁覆盖。

        Returns:
            int: 受管容器数量；**-1 表示查不出来**。调用方必须按"未知"处理，
                 绝不能当成 0——那会把配额算得极其宽松，导致超额下发靶机。
        """
        now = time.time()
        with cls._managed_count_lock:
            cached = cls._managed_count_cache
            if now - float(cached.get("at") or 0.0) < cls._MANAGED_COUNT_TTL_SEC:
                return int(cached.get("value") or 0)

        try:
            from infra.docker import ensure_client

            client = ensure_client()
            if not client:
                return cls._fallback_managed_count("Docker 客户端不可用")
            value = len(client.containers.list(all=True, filters={"label": "moegate.managed=true"}))
        except Exception as exc:
            return cls._fallback_managed_count(str(exc))

        with cls._managed_count_lock:
            cls._managed_count_cache = {"at": now, "value": value}
        return value

    @classmethod
    def invalidate_managed_count_cache(cls) -> None:
        """创建/销毁后立刻失效缓存，避免跨请求用陈旧 Docker 计数做配额判定。"""
        with cls._managed_count_lock:
            cls._managed_count_cache = {"at": 0.0, "value": 0}

    @classmethod
    def _fallback_managed_count(cls, reason: str) -> int:
        """查询失败时用上次的结果兜底；从未成功过则返回 -1（未知）。"""
        with cls._managed_count_lock:
            cached = cls._managed_count_cache
            if float(cached.get("at") or 0.0) > 0:
                logger.warning("查询 Docker 受管容器数量失败，沿用上次结果: %s", reason)
                return int(cached.get("value") or 0)
        logger.error("无法确认 Docker 受管容器数量（%s），创建请求将按未知处理", reason)
        return -1

    @staticmethod
    def _finish_shared_quota(*, consume: bool) -> None:
        if not getattr(config, "ENABLE_SHARED_QUOTA", True):
            return
        reservation_id = ContainerManager._tls_pop("reservation_ids")
        if not reservation_id:
            return
        try:
            from utils.quota_store import get_shared_quota_store

            store = get_shared_quota_store()
            (store.consume if consume else store.release)(reservation_id)
        except Exception as exc:
            logger.warning("%s共享配额预留失败: %s", "消费" if consume else "释放", exc)

    def _deny_reserve(self, reason: str, max_containers: int, slots: int) -> bool:
        logger.warning(
            "拒绝配额预留 (%s) slots=%s max=%s snapshot=%s",
            reason,
            slots,
            max_containers,
            self.get_quota_snapshot(),
        )
        return False

    def check_and_reserve(self, max_containers: int, slots: int = 1) -> bool:
        slots = max(1, int(slots))
        managed_count = self._docker_managed_count()
        if managed_count < 0:
            logger.error("Docker 受管容器数量未知，拒绝本次创建请求（slots=%s）", slots)
            return False

        reservation_id = None
        if getattr(config, "ENABLE_SHARED_QUOTA", True):
            try:
                from utils.quota_store import get_shared_quota_store

                reservation_id = get_shared_quota_store().try_reserve(
                    slots=slots,
                    max_containers=max_containers,
                    managed_count=managed_count,
                )
                if reservation_id is None:
                    return self._deny_reserve("shared", max_containers, slots)
            except Exception as exc:
                logger.warning("共享配额预留失败，回退到进程内计数: %s", exc)
                reservation_id = None

        with self._containers_lock:
            local_cached = self._real_container_count()
            # 共享层已按 Docker 占额时本地只看缓存，避免与共享层双计
            active = local_cached if reservation_id is not None else max(
                local_cached, self._docker_managed_count(), 0
            )
            pending = self._pending_slots_locked()
            if active + pending + slots <= max_containers:
                pending_id = str(uuid.uuid4())
                self._pending_entries[pending_id] = {
                    "slots": slots,
                    "created_at": time.time(),
                }
                self._tls_push("pending_ids", pending_id)
                if reservation_id is not None:
                    self._tls_push("reservation_ids", reservation_id)
                return True

        # 锁外回滚，避免 get_quota_snapshot 重入 _containers_lock
        if reservation_id is not None:
            try:
                from utils.quota_store import get_shared_quota_store

                get_shared_quota_store().release(reservation_id)
            except Exception as exc:
                logger.warning("回滚共享配额预留失败: %s", exc)
        return self._deny_reserve("local", max_containers, slots)

    def _finish_reservation(self, slots: int = 1, *, consume: bool) -> None:
        slots = max(1, int(slots))
        self._finish_shared_quota(consume=consume)
        self._release_local_pending(slots)
        self.invalidate_managed_count_cache()

    def release_reservation(self, slots: int = 1):
        """创建失败/断开：清预留，不抬 managed_floor。"""
        self._finish_reservation(slots, consume=False)

    def consume_reservation(self, slots: int = 1):
        """落盘成功：清预留；共享侧 consume 短抬 floor。"""
        self._finish_reservation(slots, consume=True)

    def add_container(self, container_id: str, container: Container, *, consume_reservation: bool = True):
        """缓存容器对象；创建流程成功时可消费一个预留名额。"""
        with self._containers_lock:
            self._containers[container_id] = container
            if consume_reservation:
                self._drop_pending_slots_locked(1)
        self.invalidate_managed_count_cache()

    def get_container(self, container_id: str) -> Optional[Container]:
        """获取容器对象（不存在则返回 None）。"""
        with self._containers_lock:
            return self._containers.get(container_id)

    def remove_container(self, container_id: str) -> Optional[Container]:
        """移除并返回容器对象（不存在则返回 None）。"""
        with self._containers_lock:
            removed = self._containers.pop(container_id, None)
        if removed is not None:
            self.invalidate_managed_count_cache()
        return removed

    def prune_stale_cached_containers(self, candidate_ids: List[str], present_ids: Set[str]) -> int:
        """清理 Docker 中已不存在的本地容器缓存，避免幽灵缓存把配额卡到 100/100。

        candidate_ids 必须是查询 Docker 之前取得的缓存 ID 快照，避免把查询期间
        新建、尚未出现在 Docker 返回结果里的容器误删。
        """
        present = {str(container_id) for container_id in present_ids}
        stale_ids = [
            str(container_id)
            for container_id in candidate_ids
            if str(container_id) not in present
        ]
        if not stale_ids:
            return 0

        with self._containers_lock:
            removed_ids = [
                container_id
                for container_id in stale_ids
                if self._containers.pop(container_id, None) is not None
            ]
        if not removed_ids:
            return 0

        with self._lifecycle_lock:
            for container_id in removed_ids:
                self._expires_at.pop(container_id, None)
                self._counts.pop(container_id, None)
        self._wake.set()
        self.invalidate_managed_count_cache()
        return len(removed_ids)

    def get_all_containers(self) -> Dict[str, Container]:
        """获取容器字典副本（不含预留占位）。"""
        with self._containers_lock:
            return {
                container_id: container
                for container_id, container in self._containers.items()
                if container is not None
            }

    def get_container_ids(self) -> List[str]:
        """获取所有真实容器 ID（不含预留占位）。"""
        with self._containers_lock:
            return [
                container_id
                for container_id, container in self._containers.items()
                if container is not None
            ]

    @staticmethod
    def compute_expires_at(ttl_seconds: int) -> int:
        return int(time.time()) + max(0, int(ttl_seconds))

    @staticmethod
    def _read_expires_at_from_labels(container: Container) -> Optional[int]:
        labels = ((container.attrs or {}).get("Config") or {}).get("Labels") or {}
        raw = labels.get(EXPIRES_AT_LABEL)
        if raw is None:
            return None
        try:
            return int(raw)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def read_expires_at(container: Container) -> Optional[int]:
        return ContainerManager._read_expires_at_from_labels(container)

    @staticmethod
    def _read_renew_count_from_labels(container: Container) -> int:
        labels = ((container.attrs or {}).get("Config") or {}).get("Labels") or {}
        raw = labels.get(RENEW_COUNT_LABEL)
        if raw is None:
            return 0
        try:
            return max(0, int(raw))
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def read_renew_count(container: Container) -> int:
        return ContainerManager._read_renew_count_from_labels(container)

    def _read_persisted_lifecycle(self, container_id: str) -> Optional[Dict[str, int]]:
        try:
            return self._lifecycle_store.get(container_id)
        except Exception as exc:
            logger.warning("读取容器 %s 生命周期持久化失败: %s", container_id, exc)
            return None

    def ensure_lifecycle_state(self, container: Container) -> None:
        """从持久化或 labels 加载生命周期状态到进程内缓存。"""
        self._resolve_expires_at(container)
        self._resolve_renew_count(container)

    def _resolve_expires_at(self, container: Container) -> Optional[int]:
        container_id = container.id
        # 先无锁读一次（dict.get 是原子操作），命中就直接返回，避免锁内做磁盘 IO
        cached = self._expires_at.get(container_id)
        if cached is not None:
            return cached

        with self._lifecycle_lock:
            cached = self._expires_at.get(container_id)
            if cached is not None:
                return cached

            persisted = self._read_persisted_lifecycle(container_id) or {}
            persisted_expires_at = persisted.get("expires_at")
            if persisted_expires_at is not None:
                self._expires_at[container_id] = persisted_expires_at
                return persisted_expires_at

            expires_at = self._read_expires_at_from_labels(container)
            if expires_at is not None:
                self._expires_at[container_id] = expires_at
            return expires_at

    def _resolve_renew_count(self, container: Container) -> int:
        container_id = container.id
        # 读盘与写回必须在同一把锁内：否则 renew 刚把计数抬高，
        # 另一线程可能用旧的 lifecycle.json 把 _counts 盖回去。
        with self._lifecycle_lock:
            if container_id in self._counts:
                return self._counts[container_id]

            persisted = self._read_persisted_lifecycle(container_id) or {}
            if "renew_count" in persisted:
                renew_count = max(0, int(persisted["renew_count"]))
            else:
                renew_count = self._read_renew_count_from_labels(container)
            self._counts[container_id] = renew_count
            return renew_count

    def _persist_lifecycle_metadata(self, container_id: str, labels: Dict[str, str]) -> None:
        expires_at = None
        renew_count = None
        if EXPIRES_AT_LABEL in labels:
            expires_at = int(labels[EXPIRES_AT_LABEL])
        if RENEW_COUNT_LABEL in labels:
            renew_count = max(0, int(labels[RENEW_COUNT_LABEL]))
        if expires_at is None and renew_count is None:
            return
        try:
            self._lifecycle_store.upsert(
                container_id,
                expires_at=expires_at,
                renew_count=renew_count,
            )
        except Exception as exc:
            logger.warning("持久化容器 %s 生命周期失败: %s", container_id, exc)

    def _update_lifecycle_metadata(self, container_id: str, labels: Dict[str, str]):
        """更新生命周期元数据。

        Docker 容器 labels 在创建后不可变；运行期变更写入进程内缓存与 lifecycle.json。
        创建时写入的 labels 仍作为无持久化记录时的初始值。
        """
        if EXPIRES_AT_LABEL in labels or RENEW_COUNT_LABEL in labels:
            with self._lifecycle_lock:
                if EXPIRES_AT_LABEL in labels:
                    try:
                        self._expires_at[container_id] = int(labels[EXPIRES_AT_LABEL])
                    except (TypeError, ValueError) as exc:
                        logger.warning("容器 %s 的 %s 无效: %s", container_id, EXPIRES_AT_LABEL, exc)
                if RENEW_COUNT_LABEL in labels:
                    try:
                        self._counts[container_id] = max(0, int(labels[RENEW_COUNT_LABEL]))
                    except (TypeError, ValueError) as exc:
                        logger.warning("容器 %s 的 %s 无效: %s", container_id, RENEW_COUNT_LABEL, exc)
        self._persist_lifecycle_metadata(container_id, labels)

    def register_container(self, container: Container, max_time: int, metadata: Optional[Dict[str, Any]] = None):
        """登记容器并设置到期销毁（进程内定时器）。

        名额预留由创建入口统一消费，这里只登记不消耗，避免重复扣减。
        """
        self.add_container(container.id, container, consume_reservation=False)
        self.set_timer(container.id, max_time, container_name=container.name, metadata=metadata)

    def _register_expiry(self, container_id: str, expires_at: int):
        """登记一个到期时间点并唤醒调度线程。

        所有容器的到期时间落在同一个最小堆里，全进程只有一条调度线程在等堆顶。
        原来每个容器一个 `threading.Timer`，几百台靶机就是几百个常驻线程；
        改成单线程 + Event 后，线程占用与容器数无关，也没有 Timer 反复创建销毁。
        """
        with self._timers_lock:
            heapq.heappush(self._expiry_heap, (int(expires_at), self._expiry_seq, container_id))
            self._expiry_seq += 1
        self._ensure_scheduler()
        self._wake.set()

    def _ensure_scheduler(self) -> None:
        thread = self._scheduler_thread
        if thread is not None and thread.is_alive():
            return
        with self._scheduler_lock:
            thread = self._scheduler_thread
            if thread is not None and thread.is_alive():
                return
            self._scheduler_running = True
            thread = threading.Thread(
                target=self._scheduler_loop,
                daemon=True,
                name="ContainerExpiryScheduler",
            )
            self._scheduler_thread = thread
            thread.start()

    def _scheduler_loop(self) -> None:
        while self._scheduler_running:
            # 先清再算：清空之后到达的 set() 会留在 Event 上，
            # 下一轮 wait 立刻返回并重新计算，不会漏掉刚登记的更早到期项。
            self._wake.clear()
            delay = self._seconds_until_next_expiry()
            if delay is None:
                self._wake.wait(_IDLE_WAIT_SEC)
                continue
            if delay > 0:
                self._wake.wait(delay)
                continue
            self._drain_due_expiries()

    def _seconds_until_next_expiry(self) -> Optional[float]:
        """距离堆顶有效到期项的秒数；堆为空时返回 None。"""
        with self._timers_lock:
            self._prune_stale_expiries_locked()
            if not self._expiry_heap:
                return None
            expires_at = int(self._expiry_heap[0][0])
        return float(expires_at) - time.time()

    def _prune_stale_expiries_locked(self) -> None:
        """丢掉堆顶已经失效的条目（续期/销毁/取消都会让旧条目失效）。"""
        while self._expiry_heap:
            expires_at, _seq, container_id = self._expiry_heap[0]
            if self._expires_at.get(container_id) == expires_at:
                break
            heapq.heappop(self._expiry_heap)

    def _pop_due_expiry(self):
        """弹出堆中仍然有效的到期项；返回 (container_id, expires_at) 或 None。"""
        now = int(time.time())
        with self._timers_lock:
            while self._expiry_heap:
                expires_at, _seq, container_id = self._expiry_heap[0]
                # 惰性删除：续期、销毁、取消都会让堆里的旧条目失效
                if self._expires_at.get(container_id) != expires_at:
                    heapq.heappop(self._expiry_heap)
                    continue
                if expires_at > now:
                    return None
                heapq.heappop(self._expiry_heap)
                return container_id, expires_at
        return None

    def _drain_due_expiries(self) -> None:
        """把已到期的容器交给执行池，销毁不占用调度线程。"""
        try:
            while True:
                due = self._pop_due_expiry()
                if due is None:
                    break
                container_id, _expires_at = due
                _expiry_executor.submit(self._trigger_destroy, container_id)
        except Exception as exc:  # pragma: no cover - 防御性分支
            logger.error("处理容器到期时发生错误: %s", exc)

    def stop_scheduler(self) -> None:
        """停止到期调度线程（进程退出前调用）。"""
        self._scheduler_running = False
        self._wake.set()
        thread = self._scheduler_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2)

    def set_timer(
        self,
        container_id: str,
        max_time: int,
        container_name: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        """设置容器的销毁定时器（初始设置，不增加续期计数）。

        创建时 labels 写入初始到期时间；运行期变更保存在进程内缓存。
        """
        expires_at = self.compute_expires_at(max_time)
        log_func = logger.debug if not config.DEBUG else logger.info
        log_func("设置容器 %s 的到期销毁时间，将在 %s 秒后销毁。", container_id, max_time)
        self._update_lifecycle_metadata(container_id, {EXPIRES_AT_LABEL: str(expires_at)})
        self._register_expiry(container_id, expires_at)

    def renew(self, container_id: str, max_time: int, max_renew_times: int):
        """续期容器（更新到期时间并增加续期计数）。"""
        container = self.get_container(container_id)
        if container is not None:
            self.ensure_lifecycle_state(container)

        with self._lifecycle_lock:
            current_count = self._counts.get(container_id, 0)
            new_count = current_count + 1

            if new_count > max_renew_times:
                logger.warning(
                    "容器 %s 续期次数已达上限 (%s/%s)，无法续期。",
                    container_id,
                    current_count,
                    max_renew_times,
                )
                raise MaxRenewTimesExceededError(container_id, current_count, max_renew_times)

            self._counts[container_id] = new_count
            logger.debug("容器 %s 续期计数已更新: %s -> %s", container_id, current_count, new_count)

        expires_at = self.compute_expires_at(max_time)
        self._update_lifecycle_metadata(
            container_id,
            {
                EXPIRES_AT_LABEL: str(expires_at),
                RENEW_COUNT_LABEL: str(new_count),
            },
        )

        log_func = logger.debug if not config.DEBUG else logger.info
        log_func(f"容器 {container_id} 续期成功，将在 {max_time} 秒后销毁。")
        self._register_expiry(container_id, expires_at)

    def cancel_timer(self, container_id: str):
        """取消到期销毁定时器。"""
        # 移掉到期时间即可让堆里的旧条目失效（惰性删除），无需在堆中查找
        with self._lifecycle_lock:
            self._expires_at.pop(container_id, None)
        self._wake.set()

    def cancel_all_timers(self):
        """取消所有到期销毁定时器。"""
        with self._timers_lock:
            self._expiry_heap.clear()
        with self._lifecycle_lock:
            self._expires_at.clear()
        self._wake.set()

    def get_expires_at(self, container_id: str) -> Optional[int]:
        """获取到期 Unix 秒；无记录时返回 None。"""
        with self._lifecycle_lock:
            cached = self._expires_at.get(container_id)
            if cached is not None:
                return int(cached)

        container = self.get_container(container_id)
        if container is not None:
            return self._resolve_expires_at(container)

        persisted = self._read_persisted_lifecycle(container_id) or {}
        expires_at = persisted.get("expires_at")
        return int(expires_at) if expires_at is not None else None

    def get_renew_count(self, container_id: str) -> int:
        """获取续期次数。"""
        with self._lifecycle_lock:
            if container_id in self._counts:
                return self._counts[container_id]

        container = self.get_container(container_id)
        if container is not None:
            return self._resolve_renew_count(container)

        persisted = self._read_persisted_lifecycle(container_id) or {}
        return max(0, int(persisted.get("renew_count") or 0))

    def remove_count(self, container_id: str):
        """清理续期计数、到期缓存与持久化记录。"""
        with self._lifecycle_lock:
            self._counts.pop(container_id, None)
            self._expires_at.pop(container_id, None)
        try:
            self._lifecycle_store.remove(container_id)
        except Exception as exc:
            logger.warning("清理容器 %s 生命周期持久化失败: %s", container_id, exc)

    def _trigger_destroy(self, container_id: str):
        """触发销毁回调。"""
        for callback in self._destroy_callbacks:
            try:
                callback(container_id)
            except Exception as e:
                logger.error("执行销毁回调时发生错误: %s", e)

    def restore_timer_from_container(self, container: Container):
        """根据容器标签恢复定时器与续期计数（启动时或 reconcile 使用）。"""
        container_id = container.id
        expires_at = self._resolve_expires_at(container)
        if expires_at is None:
            logger.debug("容器 %s 缺少 %s 标签，跳过自动到期", container_id, EXPIRES_AT_LABEL)
            return

        remaining = expires_at - int(time.time())
        self._resolve_renew_count(container)

        if remaining <= 0:
            logger.info("容器 %s 已过期（expires_at=%s），触发销毁", container_id, expires_at)
            self._trigger_destroy(container_id)
            return

        self._register_expiry(container_id, expires_at)

    def reconcile_managed_containers(self) -> int:
        """扫描 Docker 受管容器，恢复缓存与到期定时器。"""
        try:
            from infra.docker import ensure_client
            from utils.port_utils import collect_host_ports_from_containers, sync_host_ports_from_docker

            with self._containers_lock:
                self._prune_pending_locked()

            client = ensure_client()
            if not client:
                logger.warning("Docker 客户端不可用，跳过容器到期 reconcile")
                return 0

            previous_ids = self.get_container_ids()
            managed = client.containers.list(all=True, filters={"label": "moegate.managed=true"})
            seen_ids = {str(container.id) for container in managed}
            pruned = self.prune_stale_cached_containers(previous_ids, seen_ids)
            if pruned:
                logger.info("已清理本地缓存中不存在的受管容器: %d 个", pruned)
            with self._managed_count_lock:
                self._managed_count_cache = {"at": time.time(), "value": len(managed)}
            snap = self.get_quota_snapshot()
            if snap["pending"]:
                logger.info("配额对账 %s", snap)

            for container in managed:
                container_id = container.id
                self.add_container(container_id, container, consume_reservation=False)
                self.restore_timer_from_container(container)
                _report_unhealthy(container)

            sync_host_ports_from_docker(collect_host_ports_from_containers(managed))

            try:
                self._lifecycle_store.prune(seen_ids)
            except Exception as exc:
                logger.warning("清理 lifecycle.json 过期记录失败: %s", exc)

            try:
                from services.container.tap import reconcile_taps

                reconcile_taps()
            except Exception as exc:
                logger.debug("流量取证 reconcile 失败: %s", exc)

            logger.info("容器到期 reconcile 完成，受管容器数: %d", len(seen_ids))
            return len(seen_ids)
        except Exception as exc:
            logger.error("容器到期 reconcile 失败: %s", exc)
            return 0

    def _reconcile_loop(self):
        interval = max(30, int(getattr(config, "EXPIRE_RECONCILE_INTERVAL_SEC", 60) or 60))
        while self._reconcile_running:
            try:
                self.reconcile_managed_containers()
            except Exception as exc:
                logger.error("容器到期 reconcile 循环错误: %s", exc)
            # 原来用 range(interval) + sleep(1) 轮询停止标志，一轮扫 60 次；
            # Event.wait 让停止信号立即生效，也不再空转。
            if self._reconcile_stop.wait(interval):
                break

    def start_reconcile_worker(self):
        """启动后台 reconcile 线程（启动时重建定时器 + 周期性校验）。"""
        with self._reconcile_lock:
            if self._reconcile_running:
                return
            self._reconcile_stop.clear()
            self._reconcile_running = True
            self._reconcile_thread = threading.Thread(
                target=self._reconcile_loop,
                daemon=True,
                name="ContainerExpireReconcile",
            )
            self._reconcile_thread.start()
            logger.info("容器到期 reconcile 线程已启动")

    def stop_reconcile_worker(self):
        """停止后台 reconcile 线程。"""
        with self._reconcile_lock:
            self._reconcile_running = False
            self._reconcile_stop.set()
            thread = self._reconcile_thread
        if thread and thread.is_alive():
            thread.join(timeout=5)


_container_manager: Optional[ContainerManager] = None
_manager_lock = threading.Lock()


def get_container_manager() -> ContainerManager:
    """获取容器管理器单例。"""
    global _container_manager
    if _container_manager is None:
        with _manager_lock:
            if _container_manager is None:
                _container_manager = ContainerManager()
    return _container_manager


def shutdown_expiry_executor(wait: bool = True) -> None:
    """关闭到期销毁执行池（进程退出前调用）。"""
    try:
        _expiry_executor.shutdown(wait=wait)
    except Exception as exc:
        logger.debug("关闭到期执行池失败: %s", exc)
