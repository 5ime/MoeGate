"""端口分配的并发安全性测试。"""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from utils import port_utils


@pytest.fixture(autouse=True)
def _clean_state():
    with port_utils._port_allocation_lock:
        port_utils._allocating_ports.clear()
        port_utils._blocked_ports.clear()
        port_utils._synced_host_ports.clear()
    yield
    with port_utils._port_allocation_lock:
        port_utils._allocating_ports.clear()
        port_utils._blocked_ports.clear()
        port_utils._synced_host_ports.clear()


def test_concurrent_allocation_never_hands_out_duplicates(monkeypatch):
    """并发分配同一个端口区间时，不允许出现重复端口。"""
    monkeypatch.setattr(port_utils, "_check_port_available", lambda port: True)

    collected = []
    lock = threading.Lock()

    def grab(_index):
        port = port_utils.find_available_port(29000, 29100, {})
        if port is not None:
            with lock:
                collected.append(port)
        return port

    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(grab, range(50)))

    assert len(collected) == 50
    assert len(set(collected)) == 50


def test_released_port_can_be_allocated_again(monkeypatch):
    monkeypatch.setattr(port_utils, "_check_port_available", lambda port: True)
    with port_utils._port_allocation_lock:
        port_utils._synced_host_ports = {29201}  # 区间里只剩 29200 可用

    assert port_utils.find_available_port(29200, 29201, {}) == 29200
    port_utils.release_port(29200)
    assert port_utils.find_available_port(29200, 29201, {}) == 29200


def test_stale_reservation_is_reclaimed(monkeypatch):
    """异常路径漏掉 release_port 时，预留必须能被回收，而不是永久占用端口池。"""
    monkeypatch.setattr(port_utils, "_check_port_available", lambda port: True)
    monkeypatch.setattr(port_utils, "_RESERVATION_TTL_SECONDS", 0)

    with port_utils._port_allocation_lock:
        port_utils._allocating_ports[29300] = time.time() - 10
        port_utils._allocating_ports[29301] = time.time() - 10

    # 两个预留都已过期：没回收的话区间会被判定为耗尽
    assert port_utils.find_available_port(29300, 29301, {}) in (29300, 29301)


def test_unbindable_port_releases_its_reservation(monkeypatch):
    """候选端口探测失败时必须撤销预留并短期拉黑，否则会永久占住端口池。"""
    monkeypatch.setattr(port_utils, "_check_port_available", lambda port: False)

    assert port_utils.find_available_port(29400, 29401, {}) is None
    assert port_utils._allocating_ports == {}
    assert 29400 in port_utils._blocked_ports
    assert 29401 in port_utils._blocked_ports


def test_exhausted_range_returns_none(monkeypatch):
    monkeypatch.setattr(port_utils, "_check_port_available", lambda port: True)

    with port_utils._port_allocation_lock:
        port_utils._synced_host_ports = {29500, 29501}

    assert port_utils.find_available_port(29500, 29501, {}) is None
