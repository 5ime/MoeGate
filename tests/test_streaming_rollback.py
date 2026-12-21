"""流式创建中断回滚，以及落盘即 consume。"""
import uuid

import pytest

from config import config
from services.container import lifecycle
from utils.container_manager import ContainerManager


@pytest.fixture
def manager(monkeypatch):
    instance = ContainerManager()
    monkeypatch.setattr(ContainerManager, "_docker_managed_count", classmethod(lambda cls: 0))
    monkeypatch.setattr(lifecycle, "get_container_manager", lambda: instance)
    monkeypatch.setattr(lifecycle, "ensure_client", lambda: object())
    monkeypatch.setattr(instance, "_lifecycle_store", None)
    monkeypatch.setattr(config, "ENABLE_SHARED_QUOTA", False)
    return instance


def _stream():
    yield "开始构建"
    yield {"container_id": "c1", "container_name": "c1"}


def _payload():
    return {"image": "test:latest", "uid": str(uuid.uuid4()), "max_time": 60}


def test_quota_is_released_when_client_disconnects(manager, monkeypatch):
    """SSE 断开抛 GeneratorExit，必须 release。"""
    monkeypatch.setattr(lifecycle, "start_from_image_streaming", lambda **_k: _stream())
    gen = lifecycle.start_container_streaming(_payload(), config)
    assert next(gen) == "开始构建"
    assert manager.get_usage_count() == 1
    gen.close()
    assert manager.get_usage_count() == 0


def test_normal_completion_consumes_quota(manager, monkeypatch):
    monkeypatch.setattr(lifecycle, "start_from_image_streaming", lambda **_k: _stream())
    items = list(lifecycle.start_container_streaming(_payload(), config))
    assert items[0] == "开始构建"
    assert items[-1]["container_id"] == "c1"
    assert manager.get_usage_count() == 0


@pytest.mark.parametrize("streaming", [False, True])
def test_post_create_failure_leaves_no_pending(manager, monkeypatch, streaming):
    """落盘已 consume：后半段抛错不得残留 pending。"""
    monkeypatch.setattr(
        lifecycle,
        "_apply_frp_configs",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("frp boom")),
    )
    if streaming:
        monkeypatch.setattr(lifecycle, "start_from_image_streaming", lambda **_k: _stream())
        gen = lifecycle.start_container_streaming(_payload(), config)
        assert next(gen) == "开始构建"
        with pytest.raises(RuntimeError, match="frp boom"):
            list(gen)
    else:
        monkeypatch.setattr(
            lifecycle,
            "start_from_image",
            lambda **_k: {"container_id": "c1", "container_name": "c1"},
        )
        with pytest.raises(RuntimeError, match="frp boom"):
            lifecycle.start_container(_payload(), config)
    assert manager.get_usage_count() == 0


def test_consume_happens_before_post_create_work(manager, monkeypatch):
    """FRP 执行时 pending 应为 0。"""
    seen = {}
    monkeypatch.setattr(
        lifecycle,
        "start_from_image",
        lambda **_k: {"container_id": "c1", "container_name": "c1"},
    )
    monkeypatch.setattr(
        lifecycle,
        "_apply_frp_configs",
        lambda *_a, **_k: seen.update(usage=manager.get_usage_count()),
    )
    lifecycle.start_container(_payload(), config)
    assert seen["usage"] == 0
    assert manager.get_usage_count() == 0
