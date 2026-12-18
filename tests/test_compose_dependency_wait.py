"""Compose 依赖就绪等待。"""

from types import SimpleNamespace
from unittest.mock import MagicMock

from services.container.compose import _wait_service_running


def test_wait_returns_none_when_disabled():
    container = MagicMock()
    assert _wait_service_running(container, "web", SimpleNamespace(COMPOSE_DEPENDENCY_WAIT_SEC=0)) is None
    container.reload.assert_not_called()


def test_wait_succeeds_when_running(monkeypatch):
    container = MagicMock()
    container.status = "running"
    warning = _wait_service_running(container, "db", SimpleNamespace(COMPOSE_DEPENDENCY_WAIT_SEC=2))
    assert warning is None


def test_wait_warns_on_timeout(monkeypatch):
    container = MagicMock()
    container.status = "created"
    monkeypatch.setattr("services.container.compose.time.sleep", lambda *_: None)
    # 把 deadline 立刻过期：把 time.time 做成递增
    times = iter([100.0, 100.1, 103.0])
    monkeypatch.setattr("services.container.compose.time.time", lambda: next(times, 200.0))
    warning = _wait_service_running(container, "redis", SimpleNamespace(COMPOSE_DEPENDENCY_WAIT_SEC=2))
    assert warning is not None
    assert "redis" in warning
