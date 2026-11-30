"""routes/system 状态与告警路由测试。"""
from unittest.mock import MagicMock, patch

import routes.system_status as system_status_route
from config import config
from tests.conftest import create_system_test_client


def _create_client():
    return create_system_test_client()


def _auth_headers():
    return {"X-API-Key": "unit-test-key"}


def test_get_metrics_requires_auth(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.get("/api/v1/metrics")
    assert response.status_code == 401


def test_get_metrics_success(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.get("/api/v1/metrics", headers=_auth_headers())

    assert response.status_code == 200
    assert response.mimetype.startswith("text/plain")
    assert "moegate_docker_containers_total" in response.get_data(as_text=True)


def test_get_status_success(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "APP_VERSION", "0.2.0")
    monkeypatch.setattr(
        system_status_route,
        "collect_runtime_snapshot",
        lambda: {
            "system": {
                "cpu_cores": 4,
                "cpu_usage": "10%",
                "memory_total": "16GB",
                "memory_usage": "40%",
                "disk_total": "100GB",
                "disk_used": "20GB",
                "disk_usage": "20%",
            },
            "docker": {
                "docker_version": "26.0.0",
                "containers_running": 9,
                "containers_total": 12,
                "managed_running": 2,
                "managed_total": 5,
                "standalone_managed": 1,
                "compose_managed": 1,
            },
        },
    )
    monkeypatch.setattr(
        system_status_route,
        "_webui_build_info",
        lambda: {"version": "0.4.0", "built_at": "2026-01-01T00:00:00Z"},
    )

    client = _create_client()
    response = client.get("/api/v1/status", headers=_auth_headers())

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["data"]["app_version"] == "0.2.0"
    assert payload["data"]["docker_version"] == "26.0.0"
    assert payload["data"]["containers_running"] == 2
    assert payload["data"]["containers_total"] == 5
    assert payload["data"]["standalone_containers"] == 1
    assert payload["data"]["compose_containers"] == 1
    assert isinstance(payload["data"]["uptime_seconds"], int)
    assert payload["data"]["webui_build"]["version"] == "0.4.0"


def test_webui_build_info_disabled(monkeypatch):
    monkeypatch.setattr(config, "ENABLE_WEBUI", False)
    assert system_status_route._webui_build_info() is None


def test_get_status_wsl_display_name(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(system_status_route, "collect_runtime_snapshot", lambda: {"system": {}, "docker": {}})

    fake_uname = MagicMock(system="Linux", release="5.15.0-microsoft-standard-WSL2", version="#1 SMP")
    with patch.object(system_status_route.platform, "uname", return_value=fake_uname):
        client = _create_client()
        response = client.get("/api/v1/status", headers=_auth_headers())

    assert response.status_code == 200
    assert response.get_json()["data"]["system"].startswith("WSL2")


def test_trigger_test_alert_sent(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(system_status_route, "send_alert_message", lambda *_args, **_kwargs: True)

    client = _create_client()
    response = client.post("/api/v1/alerts/test", headers=_auth_headers())

    assert response.status_code == 200
    assert response.get_json()["data"]["sent"] is True


def test_trigger_test_alert_not_sent(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(system_status_route, "send_alert_message", lambda *_args, **_kwargs: False)

    client = _create_client()
    response = client.post("/api/v1/alerts/test", headers=_auth_headers())

    assert response.status_code == 200
    assert response.get_json()["data"]["sent"] is False


def test_get_alert_webhook_setting_masks_url(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "https://example.com/hook/verylongsecretpath")
    monkeypatch.setattr(config, "ALERT_WEBHOOK_TIMEOUT", 8)

    client = _create_client()
    response = client.get("/api/v1/settings/alerts/webhook", headers=_auth_headers())

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["webhook_url_set"] is True
    assert "verylongsecretpath" not in data["webhook_url"]
    assert "example.com" in data["webhook_url"]
    assert data["webhook_timeout"] == 8


def test_update_alert_webhook_rejects_invalid_url(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(
        "utils.url_validator.validate_webhook_url",
        lambda _url: (False, "不允许内网地址"),
    )

    client = _create_client()
    response = client.put(
        "/api/v1/settings/alerts/webhook",
        json={"webhook_url": "http://127.0.0.1/hook"},
        headers=_auth_headers(),
    )

    assert response.status_code == 400
