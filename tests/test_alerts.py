"""告警发送（webhook 通道）测试。"""
import json

import pytest

from utils import alerts


class FakeResponse:
    def __init__(self, status=200, data=b"{}"):
        self.status = status
        self.data = data


@pytest.fixture()
def captured(monkeypatch):
    calls = []

    def _post(url, body, timeout=None):
        calls.append({"url": url, "body": body, "timeout": timeout})
        return FakeResponse()

    monkeypatch.setattr(alerts, "post_webhook_json", _post)
    monkeypatch.setattr(alerts.config, "ALERT_WEBHOOK_TIMEOUT", 5)
    return calls


def test_generic_webhook_payload_without_snapshot(monkeypatch, captured):
    monkeypatch.setattr(alerts.config, "ALERT_WEBHOOK_URL", "https://hooks.example.com/robot")
    monkeypatch.setattr(
        alerts,
        "collect_runtime_snapshot",
        lambda: pytest.fail("不应采集运行时快照"),
    )

    ok = alerts.send_alert_message(
        "traffic_automation_detected",
        {"container_name": "student-1", "score": 3},
        fields=[{"label": "可疑等级", "value": "high"}],
        include_snapshot=False,
    )

    assert ok is True
    body = captured[0]["body"]
    assert body["event_type"] == "traffic_automation_detected"
    assert "category" not in body
    assert body["payload"]["container_name"] == "student-1"
    assert "snapshot" not in body["payload"]


def test_generic_webhook_includes_category_for_known_events(monkeypatch, captured):
    monkeypatch.setattr(alerts.config, "ALERT_WEBHOOK_URL", "https://hooks.example.com/robot")
    monkeypatch.setattr(alerts, "collect_runtime_snapshot", lambda: {})

    assert alerts.send_alert_message("container.unhealthy", {"message": "down"}, include_snapshot=False) is True
    assert captured[0]["body"]["category"] == "container_health"


def test_feishu_card_carries_custom_fields(monkeypatch, captured):
    monkeypatch.setattr(
        alerts.config,
        "ALERT_WEBHOOK_URL",
        "https://open.feishu.cn/open-apis/bot/v2/hook/abcd-1234",
    )

    ok = alerts.send_alert_message(
        "traffic_automation_detected",
        {"container_name": "student-1", "message": "工具类 User-Agent: python-requests"},
        title="MoeGate 取证告警：疑似脚本/AI 代打",
        template="orange",
        fields=[{"label": "可疑等级", "value": "high（score=3）"}],
        include_snapshot=False,
    )

    assert ok is True
    card = captured[0]["body"]["card"]
    assert card["header"]["title"]["content"] == "MoeGate 取证告警：疑似脚本/AI 代打"
    assert card["header"]["template"] == "orange"

    flat = json.dumps(card, ensure_ascii=False)
    assert "可疑等级" in flat
    assert "high（score=3）" in flat
    assert "工具类 User-Agent" in flat
    # 关闭快照后不应出现 CPU/内存这类运维字段
    assert "**CPU**" not in flat


def test_default_includes_snapshot(monkeypatch, captured):
    monkeypatch.setattr(alerts.config, "ALERT_WEBHOOK_URL", "https://hooks.example.com/robot")
    monkeypatch.setattr(alerts, "collect_runtime_snapshot", lambda: {"system": {"cpu_usage": "1.0%"}})

    assert alerts.send_alert_message("high_cpu", {"message": "cpu high"}) is True
    assert captured[0]["body"]["payload"]["snapshot"]["system"]["cpu_usage"] == "1.0%"


def test_no_webhook_configured(monkeypatch):
    monkeypatch.setattr(alerts.config, "ALERT_WEBHOOK_URL", None)

    assert alerts.send_alert_message("x", {}) is False


def test_feishu_falls_back_to_text_on_card_failure(monkeypatch):
    monkeypatch.setattr(
        alerts.config,
        "ALERT_WEBHOOK_URL",
        "https://open.feishu.cn/open-apis/bot/v2/hook/abcd-1234",
    )
    monkeypatch.setattr(alerts.config, "ALERT_WEBHOOK_TIMEOUT", 5)

    bodies = []

    def _post(url, body, timeout=None):
        bodies.append(body)
        if body.get("msg_type") == "interactive":
            return FakeResponse(status=400, data=b'{"code":19001}')
        return FakeResponse()

    monkeypatch.setattr(alerts, "post_webhook_json", _post)

    assert alerts.send_alert_message("x", {"message": "m"}, include_snapshot=False) is True
    assert bodies[-1]["msg_type"] == "text"
