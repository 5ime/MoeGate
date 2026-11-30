from flask import Flask

import routes.frp as frp_route
from config import config
from routes.frp import bp as frp_bp


class _FakeEventBus:
    def __init__(self):
        self.subscribe_calls = []
        self.unsubscribe_calls = []

    def subscribe(self, event_type, handler):
        self.subscribe_calls.append((event_type, handler))

    def unsubscribe(self, event_type, handler):
        self.unsubscribe_calls.append((event_type, handler))


def _create_client():
    app = Flask(__name__)
    app.register_blueprint(frp_bp)
    return app.test_client()


def _auth_headers():
    return {"X-API-Key": "unit-test-key"}


def test_frp_health_returns_503_when_admin_unreachable(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "ENABLE_FRP", True)
    monkeypatch.setattr(config, "FRP_SERVER_ADDR", "frp.example.com")
    monkeypatch.setattr(config, "FRP_SERVER_PORT", 7000)
    monkeypatch.setattr(config, "FRP_ADMIN_IP", "127.0.0.1")
    monkeypatch.setattr(config, "FRP_ADMIN_PORT", 7400)

    def fake_check(host, port, timeout=2.0):
        return host == "frp.example.com" and port == 7000

    monkeypatch.setattr(frp_route, "_check_tcp_connectivity", fake_check)

    client = _create_client()
    response = client.get("/api/v1/frp/health", headers=_auth_headers())

    assert response.status_code == 503
    payload = response.get_json()
    assert payload["code"] == 503
    assert payload["data"]["enabled"] is True
    assert payload["data"]["server"]["reachable"] is True
    assert payload["data"]["admin"]["reachable"] is False
    assert payload["data"]["overall_ok"] is False


def test_frp_health_returns_200_when_all_reachable(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "ENABLE_FRP", True)
    monkeypatch.setattr(config, "FRP_SERVER_ADDR", "frp.example.com")
    monkeypatch.setattr(config, "FRP_SERVER_PORT", 7000)
    monkeypatch.setattr(config, "FRP_ADMIN_IP", "127.0.0.1")
    monkeypatch.setattr(config, "FRP_ADMIN_PORT", 7400)

    monkeypatch.setattr(frp_route, "_check_tcp_connectivity", lambda host, port, timeout=2.0: True)

    client = _create_client()
    response = client.get("/api/v1/frp/health", headers=_auth_headers())

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["code"] == 200
    assert payload["data"]["overall_ok"] is True


def test_get_frp_settings(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "ENABLE_FRP", True)
    monkeypatch.setattr(config, "FRP_SERVER_ADDR", "frp.example.com")
    monkeypatch.setattr(config, "FRP_SERVER_PORT", 7000)
    monkeypatch.setattr(config, "FRP_ADMIN_IP", "127.0.0.1")
    monkeypatch.setattr(config, "FRP_ADMIN_PORT", 7400)
    monkeypatch.setattr(config, "FRP_ADMIN_USER", "admin")
    monkeypatch.setattr(config, "FRP_ADMIN_PASSWORD", "secret")
    monkeypatch.setattr(config, "FRP_USE_DOMAIN", True)
    monkeypatch.setattr(config, "FRP_DOMAIN_SUFFIX", "example.com")
    monkeypatch.setattr(config, "FRP_VHOST_HTTP_PORT", 80)

    client = _create_client()
    response = client.get("/api/v1/frp/settings", headers=_auth_headers())

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["code"] == 200
    assert payload["data"]["enabled"] is True
    assert payload["data"]["server_addr"] == "frp.example.com"
    assert payload["data"]["admin_user"] == "admin"
    assert payload["data"]["use_domain"] is True


def test_update_frp_settings_enable_and_disable(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "ENABLE_FRP", False)

    fake_bus = _FakeEventBus()
    monkeypatch.setattr("utils.frp_settings.get_event_bus", lambda: fake_bus)

    client = _create_client()

    enable_resp = client.put("/api/v1/frp/settings", json={"enabled": True}, headers=_auth_headers())
    assert enable_resp.status_code == 200
    assert config.ENABLE_FRP is True
    assert len(fake_bus.subscribe_calls) == 1
    assert fake_bus.subscribe_calls[0][0] == "container.created"

    disable_resp = client.put("/api/v1/frp/settings", json={"enabled": False}, headers=_auth_headers())
    assert disable_resp.status_code == 200
    assert config.ENABLE_FRP is False
    assert len(fake_bus.unsubscribe_calls) == 1
    assert fake_bus.unsubscribe_calls[0][0] == "container.created"


def test_update_frp_settings_rejects_non_bool(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put("/api/v1/frp/settings", json={"enabled": "true"}, headers=_auth_headers())

    assert response.status_code == 400
    payload = response.get_json()
    assert payload["code"] == 400


def test_update_frp_settings_updates_preferences(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "FRP_SERVER_ADDR", "old.example.com")
    monkeypatch.setattr(config, "FRP_SERVER_PORT", 7000)
    monkeypatch.setattr(config, "FRP_ADMIN_IP", "127.0.0.1")
    monkeypatch.setattr(config, "FRP_ADMIN_PORT", 7400)
    monkeypatch.setattr(config, "FRP_ADMIN_USER", None)
    monkeypatch.setattr(config, "FRP_ADMIN_PASSWORD", None)
    monkeypatch.setattr(config, "FRP_USE_DOMAIN", False)
    monkeypatch.setattr(config, "FRP_DOMAIN_SUFFIX", None)
    monkeypatch.setattr(config, "FRP_VHOST_HTTP_PORT", None)

    client = _create_client()
    response = client.put(
        "/api/v1/frp/settings",
        json={
            "server_addr": "frp.new.example.com",
            "server_port": 7100,
            "admin_ip": "10.0.0.2",
            "admin_port": 7500,
            "admin_user": "new-admin",
            "admin_password": "new-pass",
            "use_domain": True,
            "domain_suffix": "new.zone",
            "vhost_http_port": 8080,
        },
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["code"] == 200
    assert payload["data"]["server_addr"] == "frp.new.example.com"
    assert payload["data"]["server_port"] == 7100
    assert payload["data"]["admin_ip"] == "10.0.0.2"
    assert payload["data"]["admin_port"] == 7500
    assert payload["data"]["admin_user"] == "new-admin"
    assert payload["data"]["admin_password"] == ""
    assert payload["data"]["admin_password_set"] is True
    assert config.FRP_ADMIN_PASSWORD == "new-pass"
    assert payload["data"]["use_domain"] is True
    assert payload["data"]["domain_suffix"] == "new.zone"
    assert payload["data"]["vhost_http_port"] == 8080


def test_frp_mutation_endpoints_forbidden_when_disabled(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "ENABLE_FRP", False)

    called = {"add": 0, "update": 0, "delete": 0, "reload": 0}

    monkeypatch.setattr(frp_route, "add_proxy_config", lambda *_args, **_kwargs: (called.__setitem__("add", called["add"] + 1), (True, "ok"))[1])
    monkeypatch.setattr(frp_route, "update_proxy_config", lambda *_args, **_kwargs: (called.__setitem__("update", called["update"] + 1), (True, "ok"))[1])
    monkeypatch.setattr(frp_route, "delete_proxy_config", lambda *_args, **_kwargs: (called.__setitem__("delete", called["delete"] + 1), (True, "ok"))[1])
    monkeypatch.setattr(frp_route, "reload_frp_config", lambda *_args, **_kwargs: (called.__setitem__("reload", called["reload"] + 1), (True, "ok"))[1])

    client = _create_client()

    r1 = client.post("/api/v1/frp/proxies", json={"name": "p1", "localPort": 8080}, headers=_auth_headers())
    r2 = client.put("/api/v1/frp/proxies/p1", json={"localPort": 8081}, headers=_auth_headers())
    r3 = client.delete("/api/v1/frp/proxies/p1", headers=_auth_headers())
    r4 = client.post("/api/v1/frp/reload", headers=_auth_headers())

    assert r1.status_code == 403
    assert r2.status_code == 403
    assert r3.status_code == 403
    assert r4.status_code == 403

    assert called["add"] == 0
    assert called["update"] == 0
    assert called["delete"] == 0
    assert called["reload"] == 0
