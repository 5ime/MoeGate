"""routes/system 异常分支与校验失败测试。"""
from unittest.mock import MagicMock, patch

import routes.system_status as system_status_route
from config import config
from tests.conftest import create_system_test_client


def _create_client():
    return create_system_test_client()


def _auth_headers():
    return {"X-API-Key": "unit-test-key"}


def test_get_status_internal_error(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    def _boom():
        raise RuntimeError("snapshot failed")

    monkeypatch.setattr(system_status_route, "collect_runtime_snapshot", _boom)

    client = _create_client()
    response = client.get("/api/v1/status", headers=_auth_headers())

    assert response.status_code == 500
    assert response.get_json()["code"] == 500


def test_get_status_wsl1_display_name(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(system_status_route, "collect_runtime_snapshot", lambda: {"system": {}, "docker": {}})

    fake_uname = MagicMock(system="Linux", release="4.4.0-19041-Microsoft", version="Microsoft")
    with patch.object(system_status_route.platform, "uname", return_value=fake_uname):
        client = _create_client()
        response = client.get("/api/v1/status", headers=_auth_headers())

    assert response.status_code == 200
    assert response.get_json()["data"]["system"].startswith("WSL")


def test_get_status_docker_unavailable(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(
        system_status_route,
        "collect_runtime_snapshot",
        lambda: {"system": {}, "docker": {"docker_version": "unavailable"}},
    )

    client = _create_client()
    response = client.get("/api/v1/status", headers=_auth_headers())

    assert response.status_code == 200
    assert response.get_json()["data"]["docker_version"] == "不可用"


def test_trigger_test_alert_internal_error(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    def _boom():
        raise RuntimeError("send failed")

    monkeypatch.setattr(system_status_route, "send_alert_message", _boom)

    client = _create_client()
    response = client.post("/api/v1/alerts/test", headers=_auth_headers())

    assert response.status_code == 500


def test_update_alert_webhook_rejects_non_string_url(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/alerts/webhook",
        json={"webhook_url": 123},
        headers=_auth_headers(),
    )

    assert response.status_code == 400


def test_update_alert_webhook_rejects_invalid_timeout(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/alerts/webhook",
        json={"webhook_timeout": 0},
        headers=_auth_headers(),
    )

    assert response.status_code == 400


def test_update_alert_webhook_rejects_invalid_timeout_type(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/alerts/webhook",
        json={"webhook_timeout": "slow"},
        headers=_auth_headers(),
    )

    assert response.status_code == 400


def test_update_alert_webhook_timeout_only(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "https://example.com/hook")
    monkeypatch.setattr(config, "ALERT_WEBHOOK_TIMEOUT", 5)

    client = _create_client()
    response = client.put(
        "/api/v1/settings/alerts/webhook",
        json={"webhook_timeout": 15},
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    assert response.get_json()["data"]["webhook_timeout"] == 15
    assert config.ALERT_WEBHOOK_TIMEOUT == 15
    assert "仅当前进程生效" in response.get_json()["msg"]


def test_update_webui_rejects_non_string_api_base(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/webui",
        json={"api_base": 123, "poll_interval_sec": 30},
        headers=_auth_headers(),
    )

    assert response.status_code == 400


def test_update_webui_rejects_invalid_poll_type(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/webui",
        json={"api_base": "", "poll_interval_sec": "abc"},
        headers=_auth_headers(),
    )

    assert response.status_code == 400


def test_update_webui_rejects_invalid_max_containers_type(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/webui",
        json={"api_base": "", "poll_interval_sec": 30, "max_containers": "bad"},
        headers=_auth_headers(),
    )

    assert response.status_code == 400


def test_update_webui_rejects_invalid_max_renew_times_type(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/webui",
        json={"api_base": "", "poll_interval_sec": 30, "max_renew_times": "bad"},
        headers=_auth_headers(),
    )

    assert response.status_code == 400


def test_update_webui_rejects_max_containers_exceeds_port_pool(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "MIN_PORT", 20000)
    monkeypatch.setattr(config, "MAX_PORT", 20010)

    client = _create_client()
    response = client.put(
        "/api/v1/settings/webui",
        json={"api_base": "", "poll_interval_sec": 30, "max_containers": 50},
        headers=_auth_headers(),
    )

    assert response.status_code == 400
    assert "端口范围" in response.get_json()["msg"]


def test_update_webui_rejects_negative_max_renew_times_only(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/webui",
        json={"api_base": "", "poll_interval_sec": 30, "max_containers": 30, "max_renew_times": -1},
        headers=_auth_headers(),
    )

    assert response.status_code == 400


def test_update_networking_rejects_non_string_pool(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/networking",
        json={"compose_managed_subnet_pool": 123, "compose_managed_subnet_prefix": 24},
        headers=_auth_headers(),
    )

    assert response.status_code == 400


def test_update_networking_rejects_invalid_prefix_type(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/networking",
        json={"compose_managed_subnet_pool": "172.30.0.0/16", "compose_managed_subnet_prefix": "bad"},
        headers=_auth_headers(),
    )

    assert response.status_code == 400


def test_update_networking_applies_runtime_only(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/networking",
        json={
            "compose_managed_subnet_pool": "172.30.0.0/16",
            "compose_managed_subnet_prefix": 24,
        },
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["compose_managed_subnet_pool"] == "172.30.0.0/16"
    assert data["compose_managed_subnet_prefix"] == 24
    assert "仅当前进程生效" in response.get_json()["msg"]
