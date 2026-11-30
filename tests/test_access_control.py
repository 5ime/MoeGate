import pytest
from conftest import _disable_runtime_persist
from flask import Flask

from config import config
from middleware.ip import is_api_caller_allowed
from routes.auth import bp as auth_bp
from routes.system_settings import bp as system_settings_bp
from services import runtime_store
from utils.system_settings import parse_access_control_update


def _auth_headers():
    return {"X-API-Key": "unit-test-key"}


def _create_client():
    app = Flask(__name__)
    app.register_blueprint(system_settings_bp)
    return app.test_client()


@pytest.mark.parametrize("allowed_ips", [[], ["192.168.0.0/16"]])
def test_runtime_fixture_restores_allowed_networks(monkeypatch, allowed_ips):
    monkeypatch.setattr(config, "API_ALLOWED_IPS", allowed_ips)
    monkeypatch.setattr(config, "API_ALLOWED_NETWORKS", [])
    config.refresh_api_allowed_networks()
    original_networks = config.API_ALLOWED_NETWORKS

    with pytest.MonkeyPatch.context() as fixture_patch:
        fixture = _disable_runtime_persist.__wrapped__(fixture_patch)
        next(fixture)
        runtime_store.set("API_ALLOWED_IPS", ["10.0.0.1"])
        next(fixture, None)

    assert config.API_ALLOWED_IPS == allowed_ips
    assert config.API_ALLOWED_NETWORKS == original_networks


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


def test_webui_save_does_not_require_browser_ip():
    err, values = parse_access_control_update(
        {"allowed_ips": ["10.0.0.0/8"]},
        current_client_ip="203.0.113.9",
        require_caller_in_list=False,
    )
    assert err is None
    assert values["allowed_ips"] == ["10.0.0.0/8"]


def test_api_key_blocked_but_login_allowed(monkeypatch):
    """白名单只拦 X-API-Key；WebUI 登录不拦。"""
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "API_ALLOWED_IPS", ["10.0.0.1"])
    monkeypatch.setattr(config, "ENABLE_API_SESSION_COOKIE", True)
    monkeypatch.setattr(config, "MOEGATE_REQUIRE_IDENTITY", False)
    config.refresh_api_allowed_networks()

    app = Flask(__name__)
    app.register_blueprint(auth_bp)
    app.register_blueprint(system_settings_bp)
    client = app.test_client()

    blocked = client.get(
        "/api/v1/settings/access-control",
        headers=_auth_headers(),
        environ_base={"REMOTE_ADDR": "203.0.113.9"},
    )
    assert blocked.status_code == 403

    login = client.post(
        "/api/v1/auth/login",
        json={"api_key": "unit-test-key"},
        environ_base={"REMOTE_ADDR": "203.0.113.9"},
    )
    assert login.status_code == 200
