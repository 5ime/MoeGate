import threading
import time
from unittest.mock import MagicMock

import pytest

from config import config
from utils.container_manager import ContainerManager


def _mock_container(container_id: str):
    container = MagicMock()
    container.id = container_id
    return container


@pytest.fixture
def manager(monkeypatch):
    monkeypatch.setattr(config, "ENABLE_SHARED_QUOTA", False)
    monkeypatch.setattr(ContainerManager, "_docker_managed_count", staticmethod(lambda: 0))
    return ContainerManager()


def test_compose_reservation_is_consumed_after_success(manager):
    manager.check_and_reserve(100, slots=1)
    manager.add_container("c1", _mock_container("c1"), consume_reservation=False)
    assert manager.get_active_count() == 1
    assert manager.get_usage_count() == 2

    manager.consume_reservation(slots=1)
    assert manager.get_active_count() == 1
    assert manager.get_usage_count() == 1
    assert manager.check_and_reserve(100, slots=1)


def test_failed_create_releases_reservation(manager):
    assert manager.check_and_reserve(100, slots=1)
    manager.release_reservation(slots=1)
    assert manager.get_usage_count() == 0
    assert manager.check_and_reserve(100, slots=1)


def test_compose_reserves_all_service_slots(manager):
    assert manager.check_and_reserve(5, slots=3)
    assert manager.get_usage_count() == 3
    assert not manager.check_and_reserve(5, slots=3)

    manager.release_reservation(slots=3)
    assert manager.get_usage_count() == 0


def test_release_reservation_is_idempotent_when_pending_zero(manager):
    manager.release_reservation(slots=1)
    assert manager.get_usage_count() == 0


def test_pending_reservation_expires_by_ttl(manager, monkeypatch):
    """漏 release 时进程内 pending 必须按 TTL 回收，不能卡到重启。"""
    import utils.container_manager as cm

    monkeypatch.setattr(cm, "_PENDING_TTL_SECONDS", 30)
    assert manager.check_and_reserve(100, slots=2)
    assert manager.get_usage_count() == 2

    # 把预留时间拨回 TTL 之外，下一次读用量应自动清掉
    for entry in manager._pending_entries.values():
        entry["created_at"] = time.time() - 60

    assert manager.get_usage_count() == 0
    assert manager.check_and_reserve(100, slots=1)


def test_stale_thread_reservation_is_reaped_before_next_reserve(manager):
    """创建入口 reap：清上一请求残留（不进 check_and_reserve，以免误伤同线程多预留）。"""
    assert manager.check_and_reserve(100, slots=3)
    assert manager.get_usage_count() == 3
    manager.reap_stale_thread_reservations()
    assert manager.get_usage_count() == 0
    assert manager.check_and_reserve(100, slots=1)
    assert manager.get_quota_snapshot()["pending"] == 1


def test_quota_snapshot_splits_docker_and_pending(manager):
    manager.add_container("c1", _mock_container("c1"), consume_reservation=False)
    assert manager.check_and_reserve(100, slots=2)
    assert manager.get_quota_snapshot() == {
        "docker_managed": 0,
        "local_cached": 1,
        "pending": 2,
        "active": 1,
        "usage": 3,
    }


def test_single_container_create_consumes_reserved_slot(manager):
    assert manager.check_and_reserve(100, slots=1)
    manager.add_container("c1", _mock_container("c1"), consume_reservation=True)
    assert manager.get_active_count() == 1
    assert manager.get_usage_count() == 1


def test_limit_error_uses_usage_count_not_active_only(manager):
    for index in range(5):
        manager.add_container(f"c{index}", _mock_container(f"c{index}"), consume_reservation=False)

    for _ in range(95):
        manager.check_and_reserve(100, slots=1)

    assert manager.get_active_count() == 5
    assert manager.get_usage_count() == 100
    assert not manager.check_and_reserve(100, slots=1)


def test_shared_quota_reservation_is_released_on_consume(tmp_path, monkeypatch):
    """创建成功后必须释放跨进程预留，否则名额会一直占到 TTL 过期。"""
    import utils.quota_store as quota_store

    store = quota_store.SharedQuotaStore(str(tmp_path))
    monkeypatch.setattr(quota_store, "get_shared_quota_store", lambda *_a, **_kw: store)
    monkeypatch.setattr(config, "ENABLE_SHARED_QUOTA", True)
    monkeypatch.setattr(ContainerManager, "_docker_managed_count", staticmethod(lambda: 0))

    manager = ContainerManager()
    assert manager.check_and_reserve(2, slots=1)
    reservations, _floor = store._load_state()
    assert store._pending_slots(reservations) == 1

    manager.consume_reservation(slots=1)
    reservations, floor = store._load_state()
    assert store._pending_slots(reservations) == 0
    # 消费后抬高 floor，堵住对端读到陈旧 managed_count 的窗口
    assert store._active_floor(floor) >= 1


def test_register_container_keeps_reservation_for_caller_to_consume(manager, monkeypatch):
    """登记容器不消耗名额，避免单容器路径与 compose 路径重复扣减。"""
    monkeypatch.setattr(manager, "_lifecycle_store", MagicMock())
    container = MagicMock()
    container.id = "c1"
    container.name = "c1"
    container.attrs = {"Config": {"Labels": {}}}

    assert manager.check_and_reserve(100, slots=1)
    manager.register_container(container, 60)

    # 容器已登记，名额仍由创建入口持有
    assert manager.get_active_count() == 1
    assert manager.get_usage_count() == 2

    manager.consume_reservation(slots=1)
    assert manager.get_usage_count() == 1


def _stub_container(container_id: str):
    container = MagicMock()
    container.id = container_id
    container.name = container_id
    container.attrs = {"Config": {"Labels": {}}}
    return container


def _wait_until(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def test_expiry_uses_one_timer_for_many_containers(manager, monkeypatch):
    """几百台靶机也只应有一个调度线程，而不是每台一个。"""
    monkeypatch.setattr(manager, "_lifecycle_store", MagicMock())
    for index in range(20):
        container = _stub_container(f"c{index}")
        manager.add_container(container.id, container, consume_reservation=False)
        manager.set_timer(container.id, 3600)

    assert len(manager._expiry_heap) == 20
    assert manager._scheduler_thread is not None
    assert manager._scheduler_thread.is_alive()
    manager.cancel_all_timers()
    assert manager._expiry_heap == []


def test_expired_container_triggers_destroy_callback(manager, monkeypatch):
    monkeypatch.setattr(manager, "_lifecycle_store", MagicMock())
    destroyed = []
    manager.register_destroy_callback(destroyed.append)

    container = _stub_container("c1")
    manager.add_container(container.id, container, consume_reservation=False)
    manager.set_timer(container.id, 1)

    assert _wait_until(lambda: destroyed == ["c1"])
    manager.cancel_all_timers()


def test_renew_supersedes_previous_expiry(manager, monkeypatch):
    monkeypatch.setattr(manager, "_lifecycle_store", MagicMock())
    destroyed = []
    manager.register_destroy_callback(destroyed.append)

    container = _stub_container("c1")
    manager.add_container(container.id, container, consume_reservation=False)
    manager.set_timer(container.id, 1)
    manager.renew(container.id, 3600, 3)

    assert destroyed == []
    manager.cancel_all_timers()


def test_image_registry_concurrent_register_keeps_both(tmp_path, monkeypatch):
    """register 的 load-modify-save 必须在同一把锁内，否则并发会丢条目。"""
    import utils.image_registry as image_registry

    registry_file = tmp_path / "managed-images.json"
    monkeypatch.setattr(image_registry, "_registry_file_path", lambda: str(registry_file))
    image_registry._registry_cache = None

    barrier = threading.Barrier(2)
    errors = []

    def register_one(image_id: str):
        try:
            barrier.wait(timeout=5)
            image_registry.register_managed_image(image_id, source="test")
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [
        threading.Thread(target=register_one, args=("img-a",)),
        threading.Thread(target=register_one, args=("img-b",)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert errors == []
    records = image_registry.list_managed_image_records()
    assert "img-a" in records and "img-b" in records


def test_cancel_timer_prevents_destroy(manager, monkeypatch):
    monkeypatch.setattr(manager, "_lifecycle_store", MagicMock())
    destroyed = []
    manager.register_destroy_callback(destroyed.append)

    container = _stub_container("c1")
    manager.add_container(container.id, container, consume_reservation=False)
    manager.set_timer(container.id, 1)
    manager.cancel_timer(container.id)

    time.sleep(2)
    assert destroyed == []
    manager.cancel_all_timers()


def test_scheduler_thread_is_reused_across_registrations(manager, monkeypatch):
    """注册到期项只该唤醒调度线程，而不是每次新建一个线程。"""
    monkeypatch.setattr(manager, "_lifecycle_store", MagicMock())
    manager.set_timer("c1", 3600)
    first = manager._scheduler_thread

    for index in range(10):
        manager.set_timer(f"c{index + 2}", 3600)

    assert manager._scheduler_thread is first
    manager.stop_scheduler()
    assert _wait_until(lambda: not first.is_alive(), timeout=3)
    manager.cancel_all_timers()


def test_scheduler_is_stoppable(manager, monkeypatch):
    monkeypatch.setattr(manager, "_lifecycle_store", MagicMock())
    manager.set_timer("c1", 3600)
    thread = manager._scheduler_thread
    manager.stop_scheduler()
    assert _wait_until(lambda: not thread.is_alive(), timeout=3)
    manager.cancel_all_timers()
