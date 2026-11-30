"""容器日志跟随：时限、去重与解帧回归测试。"""
import threading
import time

from docker.errors import NotFound

from services.container import logs as logs_service
from services.container.logs import (
    _split_log_timestamp,
    iter_container_logs,
    iter_log_payloads,
)

MANAGED = {"Config": {"Labels": {"moegate.managed": "true"}, "Tty": False}}


def _frame(stream_type: int, payload: bytes) -> bytes:
    return bytes([stream_type, 0, 0, 0]) + len(payload).to_bytes(4, "big") + payload


def _ts(second: int, text: str) -> bytes:
    return f"2026-11-02T00:00:{second:02d}.000000001Z {text}\n".encode()


class _BlockingStream:
    """模拟空闲容器：docker 的 follow 流永远不返回数据，只有 close() 能唤醒。"""

    def __init__(self):
        self.closed = threading.Event()
        self.was_closed = False

    def __iter__(self):
        self.closed.wait(timeout=30)
        return iter(())

    def close(self):
        self.was_closed = True
        self.closed.set()


class _FakeContainer:
    def __init__(self, log_bytes=b"", follow=None, attrs=None):
        self.id = "full-container-id"
        self.name = "uuid-name"
        self.attrs = attrs or MANAGED
        self._log_bytes = log_bytes
        self._follow = follow
        self.follow_calls = []

    def logs(self, **kwargs):
        if kwargs.get("stream"):
            self.follow_calls.append(kwargs)
            return self._follow if self._follow is not None else iter(())
        return self._log_bytes


class _FakeClient:
    def __init__(self, container):
        self.container = container

    @property
    def containers(self):
        return self

    def get(self, container_id):
        if self.container is None:
            raise NotFound("gone")
        return self.container


def _patch(monkeypatch, container):
    monkeypatch.setattr(logs_service, "ensure_client", lambda: _FakeClient(container))


def test_idle_follow_returns_within_max_seconds(monkeypatch):
    """空闲容器不能把 SSE 连接挂死：到 max_seconds 必须关闭 docker 流并返回。

    旧实现只依赖 docker 的 `until`，而守护进程在没有新日志时不会检查 until（已用 CLI 复现），
    curl 会一直挂着直到客户端放弃，同时占住一个 gunicorn 线程。
    """
    stream = _BlockingStream()
    _patch(monkeypatch, _FakeContainer(follow=stream))

    started = time.monotonic()
    lines = list(iter_container_logs("uuid-name", tail=1, max_seconds=2))
    elapsed = time.monotonic() - started

    assert lines == []
    assert elapsed < 5
    assert stream.was_closed is True


def test_since_does_not_replay_snapshot_backlog(monkeypatch):
    """传 since 时，快照已经包含那段历史，follow 不能从头再放一遍。"""
    container = _FakeContainer(
        log_bytes=_ts(1, "line-1") + _ts(2, "line-2") + _ts(3, "line-3"),
        follow=iter([
            _ts(1, "line-1") + _ts(2, "line-2") + _ts(3, "line-3") + _ts(4, "line-4"),
        ]),
    )
    _patch(monkeypatch, container)

    lines = list(iter_container_logs("uuid-name", tail=3, since=1, max_seconds=2))

    assert lines == ["line-1", "line-2", "line-3", "line-4"]


def test_follow_strips_timestamps_when_not_requested(monkeypatch):
    container = _FakeContainer(
        log_bytes=_ts(3, "old"),
        follow=iter([_ts(4, "new")]),
    )
    _patch(monkeypatch, container)

    plain = list(iter_container_logs("uuid-name", tail=1, max_seconds=2))
    assert plain == ["old", "new"]

    marked_container = _FakeContainer(
        log_bytes=_ts(3, "old"),
        follow=iter([_ts(4, "new")]),
    )
    _patch(monkeypatch, marked_container)
    marked = list(iter_container_logs("uuid-name", tail=1, max_seconds=2, timestamps=True))
    assert marked[0].startswith("2026-11-02T00:00:03")
    assert marked[1].startswith("2026-11-02T00:00:04")


def test_split_log_timestamp_handles_plain_text():
    parsed, text = _split_log_timestamp("plain line")
    assert parsed is None
    assert text == "plain line"


def test_follow_does_not_treat_sdk_text_chunks_as_frames(monkeypatch):
    """docker SDK 的 stream=True 已经解过帧；纯文本 chunk 必须立刻输出，不能攒到窗口结束。"""
    container = _FakeContainer(
        log_bytes=b"",
        follow=iter([b"2026-11-02T00:00:01.000000001Z a\n", b"2026-11-02T00:00:02.000000001Z b\n"]),
    )
    _patch(monkeypatch, container)

    started = time.monotonic()
    lines = list(iter_container_logs("uuid-name", tail=1, max_seconds=10, max_lines=2))
    elapsed = time.monotonic() - started

    assert lines == ["a", "b"]
    assert elapsed < 2


def test_iter_log_payloads_passes_through_text_immediately():
    chunks = [b"first line\n", b"second line\n"]

    started = time.monotonic()
    payloads = list(iter_log_payloads(chunks))
    elapsed = time.monotonic() - started

    assert payloads == [b"first line\n", b"second line\n"]
    assert elapsed < 0.5


def test_iter_log_payloads_still_demuxes_frames_and_partial_start():
    full = _frame(1, b"keep\n") + _frame(1, b"next\n")

    assert list(iter_log_payloads([full])) == [b"keep\n", b"next\n"]
    # 开头 5 字节是半帧：跳到下一个合法帧头，保留 next 与后续 tail，丢掉半帧噪声
    assert list(iter_log_payloads([full[5:], _frame(1, b"tail\n")])) == [b"next\n", b"tail\n"]


def test_repeated_follow_never_exceeds_max_lines(monkeypatch):
    container = _FakeContainer(
        log_bytes=b"",
        follow=iter([_ts(i, f"n{i}") for i in range(1, 10)]),
    )
    _patch(monkeypatch, container)

    lines = list(iter_container_logs("uuid-name", tail=1, max_seconds=5, max_lines=3))
    assert len(lines) == 3
