"""容器日志读取：多路复用解帧、参数校验、受管容器校验。"""
import pytest
from docker.errors import NotFound

from core.exceptions import ContainerNotFoundError, ValidationError
from services.container import logs as logs_service
from services.container.logs import (
    MAX_BYTES,
    decode_log_bytes,
    get_container_logs,
)


def _frame(stream_type: int, payload: bytes) -> bytes:
    """构造 docker 多路复用帧：类型(1) + 填充(3) + 长度(4) + 内容。"""
    return bytes([stream_type, 0, 0, 0]) + len(payload).to_bytes(4, "big") + payload


class _FakeContainer:
    def __init__(self, attrs, log_bytes, follow_chunks=None):
        self.attrs = attrs
        self.id = "cid123"
        self.name = "target"
        self._log_bytes = log_bytes
        self._follow_chunks = follow_chunks or []
        self.logs_kwargs = None
        self.logs_calls = []

    def logs(self, **kwargs):
        self.logs_kwargs = kwargs
        self.logs_calls.append(kwargs)
        if kwargs.get("stream"):
            return iter(list(self._follow_chunks))
        return self._log_bytes


class _FakeContainers:
    def __init__(self, container):
        self._container = container

    def get(self, container_id):
        if self._container is None:
            raise NotFound("no such container")
        return self._container


class _FakeClient:
    def __init__(self, container):
        self.containers = _FakeContainers(container)


def _managed_attrs(tty=False):
    return {"Config": {"Labels": {"moegate.managed": "true"}, "Tty": tty}}


def _patch_client(monkeypatch, container):
    monkeypatch.setattr(logs_service, "ensure_client", lambda: _FakeClient(container))


def test_demux_strips_stream_headers():
    raw = _frame(1, b"hello\n") + _frame(2, b"world\n")

    assert decode_log_bytes(raw, tty=False) == "hello\nworld\n"


def test_tty_container_logs_are_not_demuxed():
    # TTY 容器的日志没有帧头，原样返回，不能误当多路复用流解
    assert decode_log_bytes(b"plain output\n", tty=True) == "plain output\n"


def test_demux_resyncs_when_stream_starts_mid_frame():
    """docker tail 按字节偏移切流时，开头常是半个帧：跳到下一个合法帧头，不能吃日志内容。"""
    full = _frame(1, b"flag{TEST_Dynamic_FLAG}\n") + _frame(1, b"second line\n")
    cut_mid_frame = full[9:]

    assert decode_log_bytes(cut_mid_frame, tty=False) == "second line\n"


def test_demux_returns_raw_when_no_frame_header_found():
    """整段都不像多路复用流时原样返回，绝不丢内容。"""
    plain = b"not a multiplexed stream\n"

    assert decode_log_bytes(plain, tty=False) == "not a multiplexed stream\n"


def test_get_container_logs_demuxes_and_splits_lines(monkeypatch):
    container = _FakeContainer(_managed_attrs(), _frame(1, b"first\n") + _frame(2, b"second\n"))
    _patch_client(monkeypatch, container)

    result = get_container_logs("target", tail=10)

    assert result["lines"] == ["first", "second"]
    assert result["line_count"] == 2
    assert result["truncated"] is False
    assert result["container_name"] == "target"
    # stdout / stderr 都要带上；非 TTY 时多取缓冲行，吸收被 tail 切坏的首帧
    assert container.logs_kwargs["stderr"] is True
    assert container.logs_kwargs["stdout"] is True
    assert container.logs_kwargs["tail"] == 10 + logs_service.TAIL_BUFFER_LINES


def test_tail_defaults_and_limits(monkeypatch):
    container = _FakeContainer(_managed_attrs(), b"")
    _patch_client(monkeypatch, container)

    get_container_logs("target")
    assert container.logs_kwargs["tail"] == logs_service.DEFAULT_TAIL + logs_service.TAIL_BUFFER_LINES

    with pytest.raises(ValidationError):
        get_container_logs("target", tail=0)
    with pytest.raises(ValidationError):
        get_container_logs("target", tail="abc")
    with pytest.raises(ValidationError):
        get_container_logs("target", tail=logs_service.MAX_TAIL + 1)


def test_tail_buffer_does_not_apply_to_tty_container(monkeypatch):
    """TTY 容器日志没有帧头，不会被切坏，无需多取。"""
    container = _FakeContainer(_managed_attrs(tty=True), b"")
    _patch_client(monkeypatch, container)

    get_container_logs("target", tail=50)

    assert container.logs_kwargs["tail"] == 50


def test_only_requested_tail_is_returned(monkeypatch):
    """多取的缓冲行不能出现在结果里。"""
    payload = b"".join(_frame(1, f"line-{i}\n".encode()) for i in range(50))
    container = _FakeContainer(_managed_attrs(), payload)
    _patch_client(monkeypatch, container)

    result = get_container_logs("target", tail=5)

    assert result["lines"] == ["line-45", "line-46", "line-47", "line-48", "line-49"]
    assert result["line_count"] == 5


def test_since_and_timestamps_are_forwarded(monkeypatch):
    container = _FakeContainer(_managed_attrs(), b"")
    _patch_client(monkeypatch, container)

    get_container_logs("target", since=1700000000, timestamps="true")

    assert container.logs_kwargs["since"] == 1700000000
    assert container.logs_kwargs["timestamps"] is True

    with pytest.raises(ValidationError):
        get_container_logs("target", since="not-a-timestamp")


def test_large_output_is_truncated_from_tail(monkeypatch):
    long_line = b"x" * (MAX_BYTES + 1024)
    container = _FakeContainer(_managed_attrs(), long_line)
    _patch_client(monkeypatch, container)

    result = get_container_logs("target")

    assert result["truncated"] is True
    assert len(result["lines"]) == 1
    assert len(result["lines"][0]) == MAX_BYTES


def test_unmanaged_container_is_reported_as_missing(monkeypatch):
    container = _FakeContainer({"Config": {"Labels": {}}}, b"secret")
    _patch_client(monkeypatch, container)

    with pytest.raises(ContainerNotFoundError):
        get_container_logs("target")


def test_missing_container_raises_not_found(monkeypatch):
    _patch_client(monkeypatch, None)

    with pytest.raises(ContainerNotFoundError):
        get_container_logs("ghost")


def test_iter_log_payloads_handles_chunk_split_mid_frame():
    """一次 chunk 只拿到半个帧时，要等下一个 chunk 补齐再产出。"""
    frame = _frame(1, b"hello world\n")
    chunks = [frame[:6], frame[6:]]

    assert list(logs_service.iter_log_payloads(chunks)) == [b"hello world\n"]


def test_iter_log_payloads_handles_multiple_frames_per_chunk():
    chunks = [_frame(1, b"a\n") + _frame(2, b"b\n")]

    assert list(logs_service.iter_log_payloads(chunks)) == [b"a\n", b"b\n"]


def test_iter_log_payloads_skips_leading_partial_frame():
    """流开头是被 tail 切坏的半帧：对齐到下一个合法帧头，不吐噪声。"""
    full = _frame(1, b"keep\n")
    chunks = [full[5:], _frame(1, b"next\n")]

    assert list(logs_service.iter_log_payloads(chunks)) == [b"next\n"]


def test_iter_log_payloads_passthrough_for_tty():
    chunks = [b"plain\n", b"more\n"]

    assert list(logs_service.iter_log_payloads(chunks, tty=True)) == [b"plain\n", b"more\n"]


def test_iter_log_payloads_passthrough_when_no_frame_header():
    """攒够一屏仍找不到帧头，就当纯文本直通，不能把日志吞掉。"""
    chunks = [b"x" * 32]

    assert list(logs_service.iter_log_payloads(chunks)) == [b"x" * 32]


def test_iter_container_logs_backlog_then_follow(monkeypatch):
    """先吐存量行，再按窗口跟随新行。"""
    container = _FakeContainer(
        _managed_attrs(),
        _frame(1, b"old-1\n") + _frame(1, b"old-2\n"),
        follow_chunks=[_frame(1, b"new-1\n"), _frame(1, b"new-2\n")],
    )
    _patch_client(monkeypatch, container)

    result = list(logs_service.iter_container_logs("target", tail=2, max_seconds=6))

    assert result[:2] == ["old-1", "old-2"]
    assert "new-1" in result and "new-2" in result
    # 跟随窗口必须带 follow 与 until，否则 docker 侧不会按时结束
    follow_calls = [c for c in container.logs_calls if c.get("follow")]
    assert follow_calls
    assert all(c.get("until") for c in follow_calls)


def test_iter_container_logs_stops_at_max_lines(monkeypatch):
    container = _FakeContainer(
        _managed_attrs(),
        _frame(1, b"a\n"),
        follow_chunks=[_frame(1, b"b\n")] * 10,
    )
    _patch_client(monkeypatch, container)

    result = list(logs_service.iter_container_logs("target", tail=1, max_seconds=6, max_lines=3))

    assert len(result) == 3


def test_iter_container_logs_respects_follow_bounds(monkeypatch):
    container = _FakeContainer(_managed_attrs(), b"", follow_chunks=[])
    _patch_client(monkeypatch, container)

    list(logs_service.iter_container_logs("target", tail=1, max_seconds=1))

    follow_calls = [c for c in container.logs_calls if c.get("follow")]
    assert follow_calls  # 至少开了一个窗口，不会被无限挂起

    with pytest.raises(ValidationError):
        list(logs_service.iter_container_logs("target", max_seconds=0))
    with pytest.raises(ValidationError):
        list(logs_service.iter_container_logs("target", max_lines="many"))


def test_iter_container_logs_rejects_unmanaged(monkeypatch):
    _patch_client(monkeypatch, _FakeContainer({"Config": {"Labels": {}}}, b""))

    with pytest.raises(ContainerNotFoundError):
        list(logs_service.iter_container_logs("target"))


def test_logs_stream_route_emits_sse_events(monkeypatch):
    """SSE 跟随接口：存量 + 跟随行都以 event: log 推送。"""
    from app import create_app
    from config import config

    container = _FakeContainer(
        _managed_attrs(),
        _frame(1, b"line-a\n"),
        follow_chunks=[_frame(1, b"line-b\n")],
    )
    _patch_client(monkeypatch, container)

    client = create_app().test_client()
    response = client.get(
        "/api/v1/containers/abc123/logs/stream?tail=5&max_seconds=2",
        headers={"X-API-Key": config.API_KEY},
    )

    assert response.status_code == 200
    assert "text/event-stream" in response.headers["Content-Type"]
    body = response.get_data(as_text=True)
    assert "event: log" in body
    assert "line-a" in body
    assert "line-b" in body


def test_logs_stream_route_allows_lines_beyond_sse_event_cap(monkeypatch):
    """SSE 事件上限跟随 max_lines，不能先被全局 SSE_MAX_LOG_EVENTS 截断成 429。"""
    from app import create_app
    from config import config

    backlog = b"".join(_frame(1, f"line-{i}\n".encode()) for i in range(2500))
    _patch_client(monkeypatch, _FakeContainer(_managed_attrs(), backlog))

    client = create_app().test_client()
    response = client.get(
        "/api/v1/containers/abc123/logs/stream?tail=5000&max_seconds=1",
        headers={"X-API-Key": config.API_KEY},
    )

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "event: error" not in body
    assert body.count("event: log") == 2500


def test_logs_stream_route_rejects_bad_max_lines(monkeypatch):
    """max_lines 非法时直接 400，不要等到流里才报错。"""
    from app import create_app
    from config import config

    _patch_client(monkeypatch, _FakeContainer(_managed_attrs(), b""))

    client = create_app().test_client()
    response = client.get(
        "/api/v1/containers/abc123/logs/stream?max_lines=abc",
        headers={"X-API-Key": config.API_KEY},
    )

    assert response.status_code == 400
    assert "max_lines" in response.get_json()["msg"]


def test_logs_route_forwards_query_params(monkeypatch):
    """路由层要把 tail / timestamps / since 原样交给服务层。"""
    from app import create_app
    from config import config

    captured = {}

    def fake_get_logs(container_id, **kwargs):
        captured["container_id"] = container_id
        captured.update(kwargs)
        return {"lines": ["ok"], "line_count": 1}

    monkeypatch.setattr("routes.containers.get_container_logs", fake_get_logs)

    client = create_app().test_client()
    response = client.get(
        "/api/v1/containers/abc123/logs?tail=50&timestamps=true&since=1700000000",
        headers={"X-API-Key": config.API_KEY},
    )

    assert response.status_code == 200
    assert captured == {
        "container_id": "abc123",
        "tail": "50",
        "timestamps": "true",
        "since": "1700000000",
    }


def test_logs_route_rejects_bad_tail(monkeypatch):
    """参数非法时返回 400，而不是把错误吞成空日志。"""
    from app import create_app
    from config import config

    _patch_client(monkeypatch, _FakeContainer(_managed_attrs(), b""))

    client = create_app().test_client()
    response = client.get(
        "/api/v1/containers/abc123/logs?tail=99999",
        headers={"X-API-Key": config.API_KEY},
    )

    assert response.status_code == 400
