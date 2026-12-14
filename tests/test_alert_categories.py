"""告警类别规范化与设置读写。"""

from utils.alert_categories import (
    category_for_event,
    normalize_enabled_categories,
)
from utils.system_alert_settings import apply_alert_webhook_update, build_alert_webhook_settings_data


def test_normalize_keeps_known_order_and_drops_unknown():
    assert normalize_enabled_categories([
        "container_lifecycle",
        "unknown",
        "container_health",
        "container_health",
        "system_resource",
    ]) == ["container_health", "system_resource", "container_lifecycle"]


def test_normalize_none_uses_defaults():
    assert normalize_enabled_categories(None) == ["container_health", "system_resource"]


def test_category_for_event_mapping():
    assert category_for_event("container.unhealthy") == "container_health"
    assert category_for_event("system.disk_high") == "system_resource"
    assert category_for_event("container.created") == "container_lifecycle"
    assert category_for_event("manual_test") is None


def test_build_settings_includes_catalog(monkeypatch):
    from config import config

    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "")
    monkeypatch.setattr(config, "ALERT_WEBHOOK_TIMEOUT", 5)
    monkeypatch.setattr(config, "ALERT_ENABLED_CATEGORIES", ["container_health"])

    data = build_alert_webhook_settings_data()
    assert data["enabled_categories"] == ["container_health"]
    assert [item["id"] for item in data["available_categories"]] == [
        "container_health",
        "system_resource",
        "container_lifecycle",
    ]


def test_apply_update_rejects_non_list_categories(monkeypatch):
    err, data = apply_alert_webhook_update({"enabled_categories": "container_health"})
    assert err
    assert data is None


def test_apply_update_persists_categories(monkeypatch):
    import services.runtime_store as runtime_store
    from config import config

    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "https://hooks.example.com/robot")
    monkeypatch.setattr(config, "ALERT_WEBHOOK_TIMEOUT", 5)
    monkeypatch.setattr(config, "ALERT_ENABLED_CATEGORIES", ["container_health"])

    called = {}

    def _set_many(values):
        for name, value in values.items():
            called[name] = value
            setattr(config, name, value)

    monkeypatch.setattr(runtime_store, "set_many", _set_many)

    err, applied = apply_alert_webhook_update({
        "enabled_categories": ["container_lifecycle", "bogus", "system_resource"],
    })
    assert err is None
    assert applied["enabled_categories"] == ["system_resource", "container_lifecycle"]
    assert called["ALERT_ENABLED_CATEGORIES"] == ["system_resource", "container_lifecycle"]
