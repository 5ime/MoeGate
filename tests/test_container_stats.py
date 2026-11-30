"""容器资源采样：非运行态短路、未托管拒绝、CPU/内存口径。"""

import pytest

from core.exceptions import ContainerNotFoundError
from services.container import info as info_module


class _FakeContainer:
    def __init__(self, stats=None, status="running", managed=True, name="student-1"):
        self.status = status
        self.name = name
        self.attrs = {"Config": {"Labels": {"moegate.managed": "true" if managed else "false"}}}
        self._stats = stats or {}

    def stats(self, stream=False):
        assert stream is False
        return self._stats


class _FakeContainers:
    def __init__(self, container):
        self._container = container

    def get(self, container_id):
        if self._container is None:
            from docker.errors import NotFound

            raise NotFound("not found")
        return self._container


class _FakeClient:
    def __init__(self, container):
        self.containers = _FakeContainers(container)


def test_stopped_container_skips_sampling(monkeypatch):
    monkeypatch.setattr(info_module, "ensure_client", lambda: _FakeClient(_FakeContainer(status="exited")))
    result = info_module.get_container_stats("abc")
    assert result == {"running": False, "status": "exited"}


def test_unmanaged_container_is_rejected(monkeypatch):
    monkeypatch.setattr(info_module, "ensure_client", lambda: _FakeClient(_FakeContainer(managed=False)))
    with pytest.raises(ContainerNotFoundError):
        info_module.get_container_stats("abc")


def test_missing_container_is_rejected(monkeypatch):
    monkeypatch.setattr(info_module, "ensure_client", lambda: _FakeClient(None))
    with pytest.raises(ContainerNotFoundError):
        info_module.get_container_stats("abc")


def test_cpu_and_memory_are_computed(monkeypatch):
    raw = {
        "cpu_stats": {
            "cpu_usage": {"total_usage": 300_000_000, "percpu_usage": [1, 2]},
            "system_cpu_usage": 2_000_000_000,
            "online_cpus": 4,
        },
        "precpu_stats": {
            "cpu_usage": {"total_usage": 100_000_000},
            "system_cpu_usage": 1_000_000_000,
        },
        "memory_stats": {"usage": 200 * 1024 * 1024, "limit": 1024 * 1024 * 1024, "stats": {"inactive_file": 50 * 1024 * 1024}},
        "networks": {"eth0": {"rx_bytes": 2048, "tx_bytes": 1024}},
        "blkio_stats": {"io_service_bytes_recursive": [{"op": "read", "value": 4096}, {"op": "write", "value": 8192}]},
        "pids_stats": {"current": 7},
    }
    monkeypatch.setattr(info_module, "ensure_client", lambda: _FakeClient(_FakeContainer(stats=raw)))

    result = info_module.get_container_stats("abc")

    assert result["running"] is True
    # (200M / 1000M) * 4 cores * 100 = 80%
    assert result["cpu_percent"] == 80.0
    assert result["memory_usage"] == 150 * 1024 * 1024
    assert result["memory_percent"] == pytest.approx(14.65, abs=0.01)
    assert result["network_rx"] == 2048
    assert result["block_write"] == 8192
    assert result["pids"] == 7
