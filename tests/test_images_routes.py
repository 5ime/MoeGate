"""routes/images 镜像管理路由集成测试。"""
from flask import Flask

import routes.images as images_route
from config import config
from core.exceptions import ContainerServiceError
from routes.images import bp as images_bp

TEST_API_KEY = "unit-test-key"


def _create_client():
    app = Flask(__name__)
    app.register_blueprint(images_bp)
    return app.test_client()


def _auth_headers():
    return {"X-API-Key": TEST_API_KEY}


def _enable_api_key(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", TEST_API_KEY)


def test_get_images_requires_auth(monkeypatch):
    _enable_api_key(monkeypatch)

    response = _create_client().get("/api/v1/images")
    assert response.status_code == 401


def test_get_images_rejects_invalid_api_key(monkeypatch):
    _enable_api_key(monkeypatch)

    response = _create_client().get(
        "/api/v1/images",
        headers={"X-API-Key": "wrong-key"},
    )
    assert response.status_code == 401


def test_get_images_success(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(
        images_route,
        "list_images",
        lambda: {"total": 1, "images": [{"id": "img-1", "tags": ["nginx:latest"]}]},
    )

    response = _create_client().get("/api/v1/images", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["total"] == 1
    assert payload["data"]["images"][0]["id"] == "img-1"


def test_get_image_detail_not_found(monkeypatch):
    _enable_api_key(monkeypatch)

    def _missing(_ref, verbose=False):
        raise ContainerServiceError("未找到指定受管镜像: missing", 404)

    monkeypatch.setattr(images_route, "get_image_detail", _missing)

    response = _create_client().get("/api/v1/images/detail/missing", headers=_auth_headers())
    assert response.status_code == 404


def test_get_image_detail_success(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(
        images_route,
        "get_image_detail",
        lambda ref, verbose=False: {"id": "img-1", "ref": ref},
    )

    response = _create_client().get("/api/v1/images/detail/nginx%3Alatest", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["ref"] == "nginx:latest"


def test_pull_image_requires_image_field(monkeypatch):
    _enable_api_key(monkeypatch)

    response = _create_client().post("/api/v1/images/pull", json={}, headers=_auth_headers())
    assert response.status_code == 400


def test_pull_image_success(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(images_route, "pull_image", lambda image: {"image": image, "status": "ok"})

    response = _create_client().post(
        "/api/v1/images/pull",
        json={"image": "nginx:latest"},
        headers=_auth_headers(),
    )
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["image"] == "nginx:latest"


def test_pull_image_stream_success(monkeypatch):
    _enable_api_key(monkeypatch)

    def _stream(_image, app_config=None):
        yield "pulling layer 1"
        yield {"image": _image, "status": "ok"}

    monkeypatch.setattr(images_route, "pull_image_streaming", _stream)

    response = _create_client().post(
        "/api/v1/images/pull/stream",
        json={"image": "nginx:latest"},
        headers=_auth_headers(),
    )
    payload = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "event: log" in payload
    assert "pulling layer 1" in payload
    assert "event: result" in payload
    assert "nginx:latest" in payload


def test_delete_image_passes_force_flag(monkeypatch):
    _enable_api_key(monkeypatch)
    captured = {}

    def _delete(ref, force=False):
        captured["ref"] = ref
        captured["force"] = force
        return {"deleted": ref, "force": force}

    monkeypatch.setattr(images_route, "delete_image", _delete)

    response = _create_client().delete(
        "/api/v1/images/nginx%3Alatest?force=1",
        headers=_auth_headers(),
    )
    payload = response.get_json()

    assert response.status_code == 200
    assert captured["ref"] == "nginx:latest"
    assert captured["force"] is True
    assert payload["data"]["deleted"] == "nginx:latest"


def test_delete_image_in_use(monkeypatch):
    _enable_api_key(monkeypatch)

    def _busy(_ref, force=False):
        raise ContainerServiceError("镜像正在被容器使用", 409)

    monkeypatch.setattr(images_route, "delete_image", _busy)

    response = _create_client().delete("/api/v1/images/busy%3Alatest", headers=_auth_headers())
    assert response.status_code == 409


def test_prune_images_success(monkeypatch):
    _enable_api_key(monkeypatch)
    monkeypatch.setattr(images_route, "prune_images", lambda: {"removed": 2})

    response = _create_client().post("/api/v1/images/prune", headers=_auth_headers())
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["data"]["removed"] == 2
