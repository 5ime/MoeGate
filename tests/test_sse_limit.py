"""SSE 并发名额：抢占、释放与上限。"""

import core.sse_helpers as sse
from config import config


def _reset():
    sse._slot_semaphore = None
    sse._slot_limit = 0
    sse._active_streams = 0


def test_acquire_until_limit(monkeypatch):
    _reset()
    monkeypatch.setattr(config, "SSE_MAX_CONCURRENT_STREAMS", 2)
    assert sse.try_acquire_stream_slot() is True
    assert sse.try_acquire_stream_slot() is True
    assert sse.active_stream_count() == 2
    assert sse.try_acquire_stream_slot() is False


def test_release_frees_slot(monkeypatch):
    _reset()
    monkeypatch.setattr(config, "SSE_MAX_CONCURRENT_STREAMS", 1)
    assert sse.try_acquire_stream_slot() is True
    assert sse.try_acquire_stream_slot() is False
    sse.release_stream_slot()
    assert sse.active_stream_count() == 0
    assert sse.try_acquire_stream_slot() is True
    sse.release_stream_slot()


def test_release_without_acquire_is_safe():
    _reset()
    sse.release_stream_slot()
    assert sse.active_stream_count() == 0


def test_guarded_stream_releases_on_error(monkeypatch):
    _reset()
    monkeypatch.setattr(config, "SSE_MAX_CONCURRENT_STREAMS", 1)
    assert sse.try_acquire_stream_slot() is True

    def boom():
        yield "event: log\ndata: x\n\n"
        raise RuntimeError("client gone")

    with __import__("pytest").raises(RuntimeError):
        list(sse.guarded_stream(boom()))
    assert sse.active_stream_count() == 0
