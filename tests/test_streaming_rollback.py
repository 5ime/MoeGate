"""流式创建被客户端中断时的回滚。"""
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


def _start(manager, monkeypatch):
    monkeypatch.setattr(lifecycle, "start_from_image_streaming", lambda **_kwargs: _stream())
    return lifecycle.start_container_streaming(
        {"image": "test:latest", "uid": str(uuid.uuid4()), "max_time": 60},
        config,
    )


def test_quota_is_released_when_client_disconnects(manager, monkeypatch):
    """客户端断开 SSE 抛的是 GeneratorExit，不是 Exception 的子类。

    不接住它，进程内 pending 与共享配额预留就永远不会被回收。
    """
    gen = _start(manager, monkeypatch)
    assert next(gen) == "开始构建"
    assert manager.get_usage_count() == 1

    gen.close()  # 模拟前端关闭连接

    assert manager.get_usage_count() == 0


def test_normal_completion_consumes_quota(manager, monkeypatch):
    """正常跑完时名额由成功路径消费，不应残留。"""
    gen = _start(manager, monkeypatch)
    items = list(gen)

    assert items[0] == "开始构建"
    assert items[-1]["container_id"] == "c1"
    assert manager.get_usage_count() == 0


def test_post_create_failure_still_consumes_streaming_quota(manager, monkeypatch):
    """容器已建好后半段抛错时，仍须 consume，不能留下幽灵 pending。"""
    monkeypatch.setattr(lifecycle, "start_from_image_streaming", lambda **_kwargs: _stream())
    monkeypatch.setattr(
        lifecycle,
        "_apply_frp_configs",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("frp boom")),
    )

    gen = lifecycle.start_container_streaming(
        {"image": "test:latest", "uid": str(uuid.uuid4()), "max_time": 60},
        config,
    )
    assert next(gen) == "开始构建"
    with pytest.raises(RuntimeError, match="frp boom"):
        list(gen)

    assert manager.get_usage_count() == 0


def test_post_create_failure_still_consumes_nonstreaming_quota(manager, monkeypatch):
    """非流式：后半段异常同样不能漏 pending。"""
    monkeypatch.setattr(
        lifecycle,
        "start_from_image",
        lambda **_kwargs: {"container_id": "c1", "container_name": "c1"},
    )
    monkeypatch.setattr(
        lifecycle,
        "_apply_frp_configs",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("frp boom")),
    )

    with pytest.raises(RuntimeError, match="frp boom"):
        lifecycle.start_container(
            {"image": "test:latest", "uid": str(uuid.uuid4()), "max_time": 60},
            config,
        )

    assert manager.get_usage_count() == 0
