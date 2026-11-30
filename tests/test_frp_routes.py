"""routes/frp 代理 CRUD、配置与设置路由测试。"""
from flask import Flask

import routes.frp as frp_route
from config import config
from routes.frp import bp as frp_bp
from services.frp.exceptions import FRPConfigError


def _create_client():
    app = Flask(__name__)
    app.register_blueprint(frp_bp)
    return app.test_client()


def _auth_headers():
    return {"X-API-Key": "unit-test-key"}


def _enable_frp(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "ENABLE_FRP", True)


def test_get_proxies_short_circuits_when_disabled(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "ENABLE_FRP", False)
    monkeypatch.setattr(
        frp_route,
        "list_proxies",
        lambda: (_ for _ in ()).throw(AssertionError("should not list")),
    )

    response = _create_client().get("/api/v1/frp/proxies", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["enabled"] is False
    assert payload["data"]["proxies"] == []


def test_get_proxies_success(monkeypatch):
    _enable_frp(monkeypatch)
    monkeypatch.setattr(frp_route, "list_proxies", lambda: [{"name": "p1"}])

    response = _create_client().get("/api/v1/frp/proxies", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["count"] == 1
    assert payload["data"]["proxies"][0]["name"] == "p1"


def test_create_proxy_success(monkeypatch):
    _enable_frp(monkeypatch)
    monkeypatch.setattr(frp_route, "add_proxy_config", lambda cfg: (True, "ok"))

    response = _create_client().post(
        "/api/v1/frp/proxies",
        json={"name": "p1", "localPort": 8080},
        headers=_auth_headers(),
    )
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["proxy"]["name"] == "p1"


def test_create_proxy_failure(monkeypatch):
    _enable_frp(monkeypatch)
    monkeypatch.setattr(frp_route, "add_proxy_config", lambda _cfg: (False, "bad config"))

    response = _create_client().post(
        "/api/v1/frp/proxies",
        json={"name": "p1", "localPort": 8080},
        headers=_auth_headers(),
    )

    assert response.status_code == 500


def test_get_proxy_detail_success(monkeypatch):
    _enable_frp(monkeypatch)
    monkeypatch.setattr(frp_route, "get_proxy_config", lambda name: {"name": name, "localPort": 80})

    response = _create_client().get("/api/v1/frp/proxies/p1", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["proxy"]["name"] == "p1"


def test_get_proxy_detail_disabled(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "ENABLE_FRP", False)

    response = _create_client().get("/api/v1/frp/proxies/p1", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["proxy"] is None


def test_get_proxy_detail_not_found(monkeypatch):
    _enable_frp(monkeypatch)

    def _raise(_name):
        raise FRPConfigError("未找到", 404)

    monkeypatch.setattr(frp_route, "get_proxy_config", _raise)

    response = _create_client().get("/api/v1/frp/proxies/missing", headers=_auth_headers())
    assert response.status_code == 404


def test_update_proxy_success(monkeypatch):
    _enable_frp(monkeypatch)
    monkeypatch.setattr(frp_route, "update_proxy_config", lambda _name, _cfg: (True, "ok"))
    monkeypatch.setattr(frp_route, "get_proxy_config", lambda name: {"name": name, "localPort": 9090})

    response = _create_client().put(
        "/api/v1/frp/proxies/p1",
        json={"localPort": 9090},
        headers=_auth_headers(),
    )
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["proxy"]["localPort"] == 9090


def test_delete_proxy_success(monkeypatch):
    _enable_frp(monkeypatch)
    monkeypatch.setattr(frp_route, "delete_proxy_config", lambda _name: (True, "ok"))

    response = _create_client().delete("/api/v1/frp/proxies/p1", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["name"] == "p1"


def test_delete_proxy_failure(monkeypatch):
    _enable_frp(monkeypatch)
    monkeypatch.setattr(frp_route, "delete_proxy_config", lambda _name: (False, "not found"))

    response = _create_client().delete("/api/v1/frp/proxies/p1", headers=_auth_headers())
    assert response.status_code == 500


def test_get_frp_config_route(monkeypatch):
    _enable_frp(monkeypatch)
    monkeypatch.setattr(frp_route, "get_frp_config", lambda: 'token = "secret"\n')
    monkeypatch.setattr(frp_route, "list_proxies", lambda: [{"name": "p1"}])

    response = _create_client().get("/api/v1/frp/config", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["config_redacted"] is True
    assert payload["data"]["proxies_count"] == 1
    assert "********" in payload["data"]["config"]


def test_get_frp_config_route_disabled(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "ENABLE_FRP", False)

    response = _create_client().get("/api/v1/frp/config", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["config"] == ""


def test_reload_frp_success(monkeypatch):
    _enable_frp(monkeypatch)
    monkeypatch.setattr(frp_route, "reload_frp_config", lambda: (True, "ok"))

    response = _create_client().post("/api/v1/frp/reload", headers=_auth_headers())
    assert response.status_code == 200


def test_reload_frp_failure(monkeypatch):
    _enable_frp(monkeypatch)
    monkeypatch.setattr(frp_route, "reload_frp_config", lambda: (False, "reload failed"))

    response = _create_client().post("/api/v1/frp/reload", headers=_auth_headers())
    assert response.status_code == 500


def test_update_frp_settings_rejects_empty_payload(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    response = _create_client().put("/api/v1/frp/settings", json={"unknown": 1}, headers=_auth_headers())
    assert response.status_code == 400


def test_update_frp_settings_rejects_invalid_port(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    response = _create_client().put(
        "/api/v1/frp/settings",
        json={"server_port": "not-int"},
        headers=_auth_headers(),
    )
    assert response.status_code == 400


def test_update_frp_settings_rejects_non_positive_port(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    response = _create_client().put(
        "/api/v1/frp/settings",
        json={"server_port": 0},
        headers=_auth_headers(),
    )
    assert response.status_code == 400


def test_update_frp_settings_rejects_non_string_server_addr(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    response = _create_client().put(
        "/api/v1/frp/settings",
        json={"server_addr": 123},
        headers=_auth_headers(),
    )
    assert response.status_code == 400


def test_update_frp_settings_skips_password_placeholder(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "FRP_ADMIN_PASSWORD", "keep-me")

    response = _create_client().put(
        "/api/v1/frp/settings",
        json={"admin_password": "********"},
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    assert config.FRP_ADMIN_PASSWORD == "keep-me"
    assert "仅当前进程生效" in response.get_json()["msg"]


def test_update_frp_settings_applies_server_addr(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    response = _create_client().put(
        "/api/v1/frp/settings",
        json={"server_addr": "frp.example.com"},
        headers=_auth_headers(),
    )
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["server_addr"] == "frp.example.com"
    assert config.FRP_SERVER_ADDR == "frp.example.com"
    assert "仅当前进程生效" in payload["msg"]


def test_check_tcp_connectivity_success(monkeypatch):
    class _Conn:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    monkeypatch.setattr(frp_route.socket, "create_connection", lambda *_a, **_k: _Conn())
    assert frp_route._check_tcp_connectivity("127.0.0.1", 7400) is True


def test_check_tcp_connectivity_failure(monkeypatch):
    def _boom(*_args, **_kwargs):
        raise OSError("refused")

    monkeypatch.setattr(frp_route.socket, "create_connection", _boom)
    assert frp_route._check_tcp_connectivity("127.0.0.1", 7400) is False
