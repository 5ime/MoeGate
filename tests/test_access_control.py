from flask import Flask

from config import config
from middleware.ip import is_api_caller_allowed
from routes.system_settings import bp as system_settings_bp


def _auth_headers():
    return {"X-API-Key": "unit-test-key"}


def _create_client():
    app = Flask(__name__)
    app.register_blueprint(system_settings_bp)
    return app.test_client()


def test_empty_whitelist_allows_all(monkeypatch):
    monkeypatch.setattr(config, "API_ALLOWED_IPS", [])
    monkeypatch.setattr(config, "API_ALLOWED_NETWORKS", [])
    assert is_api_caller_allowed("8.8.8.8") is True


def test_whitelist_blocks_unknown_ip(monkeypatch):
    monkeypatch.setattr(config, "API_ALLOWED_IPS", ["127.0.0.1"])
    config.refresh_api_allowed_networks()
    assert is_api_caller_allowed("127.0.0.1") is True
    assert is_api_caller_allowed("8.8.8.8") is False


def test_get_access_control_settings(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "API_ALLOWED_IPS", ["127.0.0.1", "192.168.0.0/16"])
    config.refresh_api_allowed_networks()

    client = _create_client()
    response = client.get(
        "/api/v1/settings/access-control",
        headers=_auth_headers(),
        environ_base={"REMOTE_ADDR": "127.0.0.1"},
    )
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["data"]["allowed_ips"] == ["127.0.0.1", "192.168.0.0/16"]
    assert payload["data"]["enabled"] is True


def test_update_access_control_requires_current_ip(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "API_ALLOWED_IPS", [])
    config.refresh_api_allowed_networks()

    client = _create_client()
    response = client.put(
        "/api/v1/settings/access-control",
        json={"allowed_ips": ["8.8.8.8"]},
        headers=_auth_headers(),
        environ_base={"REMOTE_ADDR": "127.0.0.1"},
    )
    assert response.status_code == 400
    assert "必须包含当前调用方 IP" in response.get_json()["msg"]


def test_update_access_control_success(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "API_ALLOWED_IPS", [])
    monkeypatch.setattr(config, "RUNTIME_STORE_PERSIST", False)
    config.refresh_api_allowed_networks()

    client = _create_client()
    response = client.put(
        "/api/v1/settings/access-control",
        json={"allowed_ips": ["127.0.0.1", "10.0.0.0/8"]},
        headers=_auth_headers(),
        environ_base={"REMOTE_ADDR": "127.0.0.1"},
    )
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["data"]["allowed_ips"] == ["127.0.0.1", "10.0.0.0/8"]
    assert config.API_ALLOWED_IPS == ["127.0.0.1", "10.0.0.0/8"]
