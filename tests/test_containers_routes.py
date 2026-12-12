"""routes/containers 容器 CRUD 路由集成测试。"""
from unittest.mock import MagicMock

import pytest
from flask import Flask

import routes.containers as containers_route
from config import config
from core.exceptions import ContainerNotFoundError
from routes.auth import bp as auth_bp
from routes.containers import bp as containers_bp
from services.container.lifecycle import extract_and_validate_data

TEST_API_KEY = "unit-test-key"
TEST_SESSION_SECRET = "unit-test-session-secret"


def _create_client():
    app = Flask(__name__)
    app.register_blueprint(containers_bp)
    return app.test_client()


def _create_auth_client():
    app = Flask(__name__)
    app.register_blueprint(auth_bp)
    app.register_blueprint(containers_bp)
    return app.test_client()


def _auth_headers():
    return {"X-API-Key": TEST_API_KEY}


def _enable_api_key(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", TEST_API_KEY)


@pytest.fixture
def session_auth_config(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", TEST_API_KEY)
    monkeypatch.setattr(config, "API_SESSION_SECRET", TEST_SESSION_SECRET)
    monkeypatch.setattr(config, "ENABLE_API_SESSION_COOKIE", True)
    monkeypatch.setattr(config, "ENABLE_API_CSRF", True)
    monkeypatch.setattr(config, "API_CSRF_COOKIE_NAME", "moegate_csrf")
    monkeypatch.setattr(config, "API_CSRF_HEADER_NAME", "X-CSRF-Token")
    monkeypatch.setattr(config, "API_SESSION_COOKIE_NAME", "moegate_session")


def _validate_then_stub(dto, app_config=None):
    extract_and_validate_data(dto, app_config=app_config)
    return {"container_id": "stub-id", "container_name": "stub"}


def _cookie_value(client, name):
    cookie = client.get_cookie(name)
    return cookie.value if cookie else None


def _csrf_headers(client):
    token = _cookie_value(client, config.API_CSRF_COOKIE_NAME)
    if not token:
        return {}
    return {config.API_CSRF_HEADER_NAME: token}


def test_get_containers_requires_auth(monkeypatch):
    _enable_api_key(monkeypatch)

    response = _create_client().get("/api/v1/containers")
    assert response.status_code == 401


def test_get_containers_rejects_invalid_api_key(monkeypatch):
    _enable_api_key(monkeypatch)

    response = _create_client().get(
        "/api/v1/containers",
        headers={"X-API-Key": "wrong-key"},
    )
    assert response.status_code == 401


def test_get_containers_success(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(
        containers_route,
        "list_containers",
        lambda: {"total": 1, "containers": [{"id": "abc", "managed": True}]},
    )

    response = _create_client().get("/api/v1/containers", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["total"] == 1
    assert payload["data"]["containers"][0]["managed"] is True


def test_list_containers_uses_managed_label_filter(monkeypatch):
    _enable_api_key(monkeypatch)
    captured = {}

    fake_containers = MagicMock()
    fake_containers.list.return_value = []

    fake_client = MagicMock()
    fake_client.containers = fake_containers

    def _capture_list(all=False, filters=None, ignore_removed=False):
        captured["all"] = all
        captured["filters"] = filters
        captured["ignore_removed"] = ignore_removed
        return []

    fake_containers.list.side_effect = _capture_list
    monkeypatch.setattr("services.container.info.ensure_client", lambda: fake_client)

    response = _create_client().get("/api/v1/containers", headers=_auth_headers())

    assert response.status_code == 200
    assert captured["all"] is True
    assert captured["filters"] == {"label": "moegate.managed=true"}
    assert captured["ignore_removed"] is True


def test_get_container_non_managed_returns_404(monkeypatch):
    _enable_api_key(monkeypatch)

    fake_container = MagicMock()
    fake_container.attrs = {"Config": {"Labels": {"moegate.managed": "false"}}}

    fake_containers = MagicMock()
    fake_containers.get.return_value = fake_container

    fake_client = MagicMock()
    fake_client.containers = fake_containers
    monkeypatch.setattr("services.container.info.ensure_client", lambda: fake_client)

    response = _create_client().get("/api/v1/containers/unmanaged-id", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 404
    assert "未找到指定容器" in payload["msg"]


def test_get_container_managed_success(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(
        containers_route,
        "get_container_detail",
        lambda container_id, verbose=False: {"container_id": container_id, "container_name": "demo"},
    )

    response = _create_client().get("/api/v1/containers/managed-id", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["container_id"] == "managed-id"


def test_create_container_requires_auth(monkeypatch):
    _enable_api_key(monkeypatch)

    response = _create_client().post("/api/v1/containers", json={"image": "nginx:latest"})
    assert response.status_code == 401


def test_create_container_rejects_invalid_api_key(monkeypatch):
    _enable_api_key(monkeypatch)

    response = _create_client().post(
        "/api/v1/containers",
        json={"image": "nginx:latest"},
        headers={"X-API-Key": "wrong-key"},
    )
    assert response.status_code == 401


def test_create_container_rejects_non_json_body(monkeypatch):
    _enable_api_key(monkeypatch)

    response = _create_client().post(
        "/api/v1/containers",
        data="image=nginx",
        headers={**_auth_headers(), "Content-Type": "application/x-www-form-urlencoded"},
    )
    assert response.status_code == 400


def test_create_container_rejects_missing_source(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(containers_route, "start_container", _validate_then_stub)

    response = _create_client().post("/api/v1/containers", json={}, headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 400
    assert "path 或 image" in payload["msg"]


def test_create_container_rejects_path_and_image_together(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(containers_route, "start_container", _validate_then_stub)

    response = _create_client().post(
        "/api/v1/containers",
        json={"path": "demo", "image": "nginx:latest"},
        headers=_auth_headers(),
    )
    payload = response.get_json()

    assert response.status_code == 400
    assert "不能同时提供" in payload["msg"]


def test_create_container_rejects_invalid_port_mappings(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(containers_route, "start_container", _validate_then_stub)

    response = _create_client().post(
        "/api/v1/containers",
        json={"image": "nginx:latest", "port_mappings": ["bad-format"]},
        headers=_auth_headers(),
    )
    payload = response.get_json()

    assert response.status_code == 400
    assert "port_mappings" in payload["msg"]


def test_create_container_rejects_conflicting_port_options(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(containers_route, "start_container", _validate_then_stub)

    response = _create_client().post(
        "/api/v1/containers",
        json={
            "image": "nginx:latest",
            "port_mappings": ["8080:80"],
            "min_port": 10000,
        },
        headers=_auth_headers(),
    )
    payload = response.get_json()

    assert response.status_code == 400
    assert "只能二选一" in payload["msg"]


def test_create_container_success(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(containers_route, "start_container", _validate_then_stub)

    response = _create_client().post(
        "/api/v1/containers",
        json={"image": "nginx:latest"},
        headers=_auth_headers(),
    )
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["container_id"] == "stub-id"


def test_delete_container_requires_auth(monkeypatch):
    _enable_api_key(monkeypatch)

    response = _create_client().delete("/api/v1/containers/demo-id")
    assert response.status_code == 401


def test_delete_container_success(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(
        containers_route,
        "stop_container",
        lambda dto: {"container_id": dto["container_id"], "task_id": "task-1"},
    )

    response = _create_client().delete("/api/v1/containers/demo-id", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 202
    assert payload["data"]["container_id"] == "demo-id"


def test_restart_container_non_managed_returns_404(monkeypatch):
    _enable_api_key(monkeypatch)

    def _not_found(dto):
        raise ContainerNotFoundError(dto["container_id"])

    monkeypatch.setattr(containers_route, "restart_container", _not_found)

    response = _create_client().patch("/api/v1/containers/unmanaged-id", headers=_auth_headers())
    assert response.status_code == 404


def test_create_container_session_without_csrf_returns_403(session_auth_config):
    client = _create_auth_client()
    login = client.post("/api/v1/auth/login", json={"api_key": TEST_API_KEY})
    assert login.status_code == 200

    response = client.post("/api/v1/containers", json={"image": "nginx:latest"})
    payload = response.get_json()

    assert response.status_code == 403
    assert "CSRF" in payload["msg"]


def test_delete_container_session_without_csrf_returns_403(session_auth_config):
    client = _create_auth_client()
    login = client.post("/api/v1/auth/login", json={"api_key": TEST_API_KEY})
    assert login.status_code == 200

    response = client.delete("/api/v1/containers/demo-id")
    payload = response.get_json()

    assert response.status_code == 403
    assert "CSRF" in payload["msg"]


def test_create_container_session_with_csrf_succeeds(session_auth_config, monkeypatch):
    monkeypatch.setattr(containers_route, "start_container", _validate_then_stub)
    client = _create_auth_client()
    login = client.post("/api/v1/auth/login", json={"api_key": TEST_API_KEY})
    assert login.status_code == 200

    response = client.post(
        "/api/v1/containers",
        json={"image": "nginx:latest"},
        headers=_csrf_headers(client),
    )

    assert response.status_code == 200


def test_get_compose_project_success(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(
        containers_route,
        "get_compose_project_detail",
        lambda compose_project_id, verbose=False: {
            "compose_project_id": compose_project_id,
            "total": 2,
            "containers": [{"container_id": "a"}, {"container_id": "b"}],
        },
    )

    response = _create_client().get("/api/v1/containers/project/proj-1", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["compose_project_id"] == "proj-1"
    assert payload["data"]["total"] == 2


def test_get_compose_project_not_found(monkeypatch):
    _enable_api_key(monkeypatch)

    def _missing(compose_project_id, verbose=False):
        raise ContainerNotFoundError(compose_project_id)

    monkeypatch.setattr(containers_route, "get_compose_project_detail", _missing)

    response = _create_client().get("/api/v1/containers/project/missing", headers=_auth_headers())
    assert response.status_code == 404


def test_delete_compose_project_returns_202(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(
        containers_route,
        "stop_compose_project",
        lambda dto: {"compose_project_id": dto["compose_project_id"], "task_id": "task-compose"},
    )

    response = _create_client().delete("/api/v1/containers/project/proj-1", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 202
    assert payload["data"]["compose_project_id"] == "proj-1"


def test_get_compose_destroy_status_success(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(
        containers_route,
        "get_compose_project_destroy_status",
        lambda dto: {"compose_project_id": dto["compose_project_id"], "status": "completed"},
    )

    response = _create_client().get(
        "/api/v1/containers/project/proj-1/destroy-status",
        headers=_auth_headers(),
    )
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["status"] == "completed"


def test_renew_compose_project_success(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(
        containers_route,
        "renew_compose_project",
        lambda dto, app_config=None: {"compose_project_id": dto["compose_project_id"], "renewed": True},
    )

    response = _create_client().post(
        "/api/v1/containers/project/proj-1/renew",
        headers=_auth_headers(),
    )
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["renewed"] is True
