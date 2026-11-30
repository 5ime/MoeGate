"""事件通知：入队、冷却与关闭开关。"""

import time

import pytest

import utils.notify as notify
from config import config


@pytest.fixture(autouse=True)
def _reset_notify_state(monkeypatch):
    monkeypatch.setattr(notify, "_worker_started", False, raising=False)
    monkeypatch.setattr(notify, "_watch_started", False, raising=False)
    monkeypatch.setattr(notify, "_last_sent", {}, raising=False)
    monkeypatch.setattr(notify, "_queue", notify.queue.Queue(maxsize=10), raising=False)
    yield


def test_disabled_without_webhook(monkeypatch):
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", None)
    assert notify.notify("container.unhealthy", {"message": "x"}) is False


def test_disabled_when_event_notifications_off(monkeypatch):
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "https://hooks.example.com/robot")
    monkeypatch.setattr(config, "ALERT_EVENT_NOTIFICATIONS", False)
    assert notify.notify("container.unhealthy", {"message": "x"}) is False


def test_lifecycle_off_by_default(monkeypatch):
    """创建/销毁默认不推，避免正常开靶刷屏。"""
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "https://hooks.example.com/robot")
    monkeypatch.setattr(config, "ALERT_EVENT_NOTIFICATIONS", True)
    monkeypatch.setattr(config, "ALERT_LIFECYCLE_NOTIFICATIONS", False)
    assert notify.notify_container_created({
        "container_id": "abc123",
        "container_name": "student-1",
    }) is False
    assert notify.notify_container_destroyed("abc123", "student-1") is False


def test_alerts_still_work_when_lifecycle_off(monkeypatch):
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "https://hooks.example.com/robot")
    monkeypatch.setattr(config, "ALERT_EVENT_NOTIFICATIONS", True)
    monkeypatch.setattr(config, "ALERT_LIFECYCLE_NOTIFICATIONS", False)
    monkeypatch.setattr(notify, "send_alert_message", lambda *args, **kwargs: True)
    assert notify.notify("container.unhealthy", {"message": "down"}) is True


def test_enqueues_and_sends_in_background(monkeypatch):
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "https://hooks.example.com/robot")
    monkeypatch.setattr(config, "ALERT_EVENT_NOTIFICATIONS", True)

    sent = []
    monkeypatch.setattr(notify, "send_alert_message", lambda event, payload, **kwargs: sent.append((event, payload)))

    assert notify.notify("container.unhealthy", {"message": "x"}, title="t") is True
    for _ in range(50):
        if sent:
            break
        time.sleep(0.02)
    assert sent and sent[0][0] == "container.unhealthy"


def test_cooldown_suppresses_repeat(monkeypatch):
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "https://hooks.example.com/robot")
    monkeypatch.setattr(config, "ALERT_EVENT_NOTIFICATIONS", True)
    monkeypatch.setattr(notify, "send_alert_message", lambda *args, **kwargs: True)

    assert notify.notify("system.disk_high", {}, cooldown_seconds=60) is True
    assert notify.notify("system.disk_high", {}, cooldown_seconds=60) is False


def test_container_created_payload(monkeypatch):
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "https://hooks.example.com/robot")
    monkeypatch.setattr(config, "ALERT_EVENT_NOTIFICATIONS", True)
    monkeypatch.setattr(config, "ALERT_LIFECYCLE_NOTIFICATIONS", True)
    captured = {}
    monkeypatch.setattr(notify, "notify", lambda event, payload, **kwargs: captured.update(
        {"event": event, "payload": payload, "kwargs": kwargs}
    ) or True)

    assert notify.notify_container_created({
        "container_id": "abc123",
        "container_name": "student-1",
        "ports": {"80/tcp": "20001"},
    })
    assert captured["event"] == "container.created"
    assert captured["payload"]["container_name"] == "student-1"
    assert captured["kwargs"]["template"] == "green"


def test_container_destroyed_reason(monkeypatch):
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "https://hooks.example.com/robot")
    monkeypatch.setattr(config, "ALERT_EVENT_NOTIFICATIONS", True)
    monkeypatch.setattr(config, "ALERT_LIFECYCLE_NOTIFICATIONS", True)
    captured = {}
    monkeypatch.setattr(notify, "notify", lambda event, payload, **kwargs: captured.update(payload) or True)

    notify.notify_container_destroyed("abc123", "student-1", "到期自动回收")
    assert captured["message"] == "到期自动回收"


def test_queue_full_drops_without_raising(monkeypatch):
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "https://hooks.example.com/robot")
    monkeypatch.setattr(config, "ALERT_EVENT_NOTIFICATIONS", True)
    monkeypatch.setattr(notify, "_ensure_worker", lambda: None)
    monkeypatch.setattr(notify, "_queue", notify.queue.Queue(maxsize=1), raising=False)
    notify._queue.put_nowait(("x", {}, {}))

    assert notify.notify("container.unhealthy", {"message": "y"}) is False


def test_disk_watch_disabled_when_threshold_zero(monkeypatch):
    monkeypatch.setattr(config, "ALERT_DISK_PERCENT", 0)
    assert notify.start_disk_watch() is False


def test_disk_watch_starts_even_without_webhook(monkeypatch):
    """webhook 可能稍后才配置，巡检线程要提前跑起来。"""
    monkeypatch.setattr(config, "ALERT_DISK_PERCENT", 85)
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", None)
    monkeypatch.setattr(notify, "_watch_started", False, raising=False)

    started = []
    monkeypatch.setattr(notify.threading, "Thread", lambda **kwargs: started.append(kwargs) or type("T", (), {"start": lambda self: None})())

    assert notify.start_disk_watch() is True
    assert started and started[0]["name"] == "moegate-disk-watch"
