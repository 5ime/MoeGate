"""配额预留高压并发：不超额、不泄漏、跨实例对账。"""
from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock

import pytest

from config import config
from utils.container_manager import ContainerManager
import utils.quota_store as quota_store


@pytest.fixture
def shared_store(tmp_path, monkeypatch):
    store = quota_store.SharedQuotaStore(str(tmp_path))
    monkeypatch.setattr(quota_store, "get_shared_quota_store", lambda *_a, **_kw: store)
    monkeypatch.setattr(config, "ENABLE_SHARED_QUOTA", True)
    yield store
    quota_store.reset_shared_quota_store_for_tests()


@pytest.fixture
def docker_world(monkeypatch):
    counter = {"value": 0}
    lock = threading.Lock()

    def docker_count(cls=None):
        with lock:
            return int(counter["value"])

    monkeypatch.setattr(ContainerManager, "_docker_managed_count", classmethod(docker_count))
    return counter, lock


def _land(manager, counter, lock, cid: str) -> None:
    """先登记+consume，再暴露 Docker 计数，避免落盘窗双计。"""
    manager.add_container(cid, MagicMock(id=cid), consume_reservation=False)
    manager.consume_reservation(slots=1)
    with lock:
        counter["value"] += 1


def test_concurrent_local_reserve_and_release(monkeypatch, docker_world):
    """单进程：不超额；release 立即恢复；多 slot 不超卖。"""
    monkeypatch.setattr(config, "ENABLE_SHARED_QUOTA", False)
    manager = ContainerManager()
    max_containers = 24

    with ThreadPoolExecutor(max_workers=32) as pool:
        ok = sum(1 for r in pool.map(lambda _: manager.check_and_reserve(max_containers), range(100)) if r)
    assert ok == max_containers == manager.get_usage_count()

    with ThreadPoolExecutor(max_workers=32) as pool:
        list(pool.map(lambda _: manager.release_reservation(), range(max_containers)))
    assert manager.get_usage_count() == 0

    slots = 3
    with ThreadPoolExecutor(max_workers=16) as pool:
        multi = sum(
            slots
            for r in pool.map(lambda _: manager.check_and_reserve(max_containers, slots=slots), range(40))
            if r
        )
    assert multi == max_containers
    assert not manager.check_and_reserve(max_containers, slots=1)


def test_concurrent_land_mixed_and_reap(monkeypatch, docker_world):
    """落盘 consume / 失败 release / 入口 reap：pending 清零且不超额。"""
    monkeypatch.setattr(config, "ENABLE_SHARED_QUOTA", False)
    counter, lock = docker_world
    manager = ContainerManager()
    max_containers = 30
    landed = []
    land_lock = threading.Lock()

    def create_one(index: int):
        manager.reap_stale_thread_reservations()
        if not manager.check_and_reserve(max_containers, slots=1):
            return
        if index % 5 == 0:
            manager.release_reservation(slots=1)
            return
        cid = f"c-{index}-{uuid.uuid4().hex[:8]}"
        _land(manager, counter, lock, cid)
        with land_lock:
            landed.append(cid)

    with ThreadPoolExecutor(max_workers=40) as pool:
        list(pool.map(create_one, range(120)))

    snap = manager.get_quota_snapshot()
    assert snap["pending"] == 0
    assert len(landed) == counter["value"] == snap["usage"] <= max_containers

    assert manager.check_and_reserve(200, slots=3)
    manager.reap_stale_thread_reservations()
    assert manager.get_quota_snapshot()["pending"] == 0


def test_shared_quota_never_over_allocates(shared_store, docker_world):
    """双 manager 抢预留：合计不得超过 max。"""
    max_containers = 25
    managers = [ContainerManager(), ContainerManager()]
    ok = []
    ok_lock = threading.Lock()

    def attempt(pair):
        index, manager = pair
        if manager.check_and_reserve(max_containers, slots=1):
            with ok_lock:
                ok.append(index)

    with ThreadPoolExecutor(max_workers=40) as pool:
        list(pool.map(attempt, [(i, managers[i % 2]) for i in range(200)]))

    reservations, _ = shared_store._load_state()
    pending = shared_store._pending_slots(shared_store._prune_reservations(reservations))
    assert len(ok) == pending == max_containers
    assert managers[0].check_and_reserve(max_containers, slots=1) is False


def test_shared_quota_land_fills_cap(shared_store, docker_world):
    """双 manager 落盘：打满 max，共享 pending 清空。"""
    counter, lock = docker_world
    max_containers = 20
    managers = [ContainerManager(), ContainerManager()]
    landed = []
    land_lock = threading.Lock()

    def create_one(index: int):
        manager = managers[index % 2]
        manager.reap_stale_thread_reservations()
        if not manager.check_and_reserve(max_containers, slots=1):
            return
        _land(manager, counter, lock, f"x-{index}")
        with land_lock:
            landed.append(index)

    with ThreadPoolExecutor(max_workers=32) as pool:
        list(pool.map(create_one, range(80)))

    reservations, _ = shared_store._load_state()
    assert len(landed) == counter["value"] == max_containers
    assert shared_store._pending_slots(shared_store._prune_reservations(reservations)) == 0
    for manager in managers:
        assert manager.get_quota_snapshot()["pending"] == 0


def test_file_lock_serializes_same_process_writers(tmp_path):
    from utils.file_lock import exclusive_file_lock

    lock_path = str(tmp_path / "quota.lock")
    counter_path = tmp_path / "counter.txt"
    counter_path.write_text("0", encoding="utf-8")

    def bump(_i):
        with exclusive_file_lock(lock_path):
            n = int(counter_path.read_text(encoding="utf-8"))
            counter_path.write_text(str(n + 1), encoding="utf-8")

    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(bump, range(80)))
    assert int(counter_path.read_text(encoding="utf-8")) == 80
