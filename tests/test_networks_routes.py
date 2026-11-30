"""routes/networks 受管网络路由集成测试。"""
from flask import Flask

import routes.networks as networks_route
from config import config
from core.exceptions import ContainerNotFoundError, ValidationError
from routes.networks import bp as networks_bp

TEST_API_KEY = "unit-test-key"


def _create_client():
    app = Flask(__name__)
    app.register_blueprint(networks_bp)
    return app.test_client()


def _auth_headers():
    return {"X-API-Key": TEST_API_KEY}


def _enable_api_key(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", TEST_API_KEY)


def test_get_networks_requires_auth(monkeypatch):
    _enable_api_key(monkeypatch)

    response = _create_client().get("/api/v1/networks")
    assert response.status_code == 401


def test_get_networks_success(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(
        networks_route,
        "list_managed_networks",
        lambda: {"total": 1, "networks": [{"id": "net-1", "name": "lab-net"}]},
    )

    response = _create_client().get("/api/v1/networks", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["total"] == 1
    assert payload["data"]["networks"][0]["name"] == "lab-net"


def test_get_network_not_found(monkeypatch):
    _enable_api_key(monkeypatch)

    def _missing(_network_id):
        raise ContainerNotFoundError(_network_id)

    monkeypatch.setattr(networks_route, "get_managed_network_detail", _missing)

    response = _create_client().get("/api/v1/networks/missing", headers=_auth_headers())
    assert response.status_code == 404


def test_create_network_requires_name(monkeypatch):
    _enable_api_key(monkeypatch)

    response = _create_client().post("/api/v1/networks", json={}, headers=_auth_headers())
    assert response.status_code == 400


def test_create_network_rejects_invalid_subnet(monkeypatch):
    _enable_api_key(monkeypatch)

    def _validate(_payload):
        raise ValidationError("字段 subnet 必须是合法的 CIDR 网段，例如 172.33.0.0/24")

    monkeypatch.setattr(networks_route, "create_managed_network", _validate)

    response = _create_client().post(
        "/api/v1/networks",
        json={"name": "lab-net", "subnet": "bad-cidr"},
        headers=_auth_headers(),
    )
    payload = response.get_json()

    assert response.status_code == 400
    assert "subnet" in payload["msg"]


def test_create_network_success(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(
        networks_route,
        "create_managed_network",
        lambda payload: {"id": "net-1", "name": payload["name"]},
    )

    response = _create_client().post(
        "/api/v1/networks",
        json={"name": "lab-net", "subnet": "172.33.0.0/24"},
        headers=_auth_headers(),
    )
    payload = response.get_json()

    assert response.status_code == 201
    assert payload["data"]["name"] == "lab-net"


def test_update_network_rejects_in_use(monkeypatch):
    _enable_api_key(monkeypatch)

    def _busy(_network_id, _payload):
        raise ValidationError("当前网络正在被容器占用，无法修改；请先断开或删除相关容器")

    monkeypatch.setattr(networks_route, "update_managed_network", _busy)

    response = _create_client().put(
        "/api/v1/networks/net-1",
        json={"name": "renamed"},
        headers=_auth_headers(),
    )
    assert response.status_code == 400


def test_update_network_success(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(
        networks_route,
        "update_managed_network",
        lambda network_id, payload: {"id": network_id, "name": payload.get("name", "lab-net")},
    )

    response = _create_client().put(
        "/api/v1/networks/net-1",
        json={"name": "lab-net-2"},
        headers=_auth_headers(),
    )
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["name"] == "lab-net-2"


def test_delete_network_rejects_in_use(monkeypatch):
    _enable_api_key(monkeypatch)

    def _busy(_network_id):
        raise ValidationError("当前网络正在被容器占用，无法删除")

    monkeypatch.setattr(networks_route, "delete_managed_network", _busy)

    response = _create_client().delete("/api/v1/networks/net-1", headers=_auth_headers())
    assert response.status_code == 400


def test_delete_network_success(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(
        networks_route,
        "delete_managed_network",
        lambda network_id: {"id": network_id, "deleted": True},
    )

    response = _create_client().delete("/api/v1/networks/net-1", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["deleted"] is True
