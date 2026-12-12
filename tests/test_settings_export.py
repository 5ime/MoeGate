"""配置导出/导入：不泄漏凭证，按段落独立生效。"""

from config import config
from tests.conftest import create_system_test_client


def _client():
    return create_system_test_client()


def _headers():
    return {"X-API-Key": "unit-test-key"}


def test_export_omits_credentials(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "https://hooks.example.com/secret-token")
    monkeypatch.setattr(config, "IMAGE_SOURCE", "mirror.local")
    monkeypatch.setattr(config, "ALLOW_BUILD_IMAGE_REUSE", False)

    response = _client().get("/api/v1/settings/export", headers=_headers())
    assert response.status_code == 200
    data = response.get_json()["data"]

    assert data["schema"] == 1
    assert data["image_source"]["image_source"] == "mirror.local"
    assert data["image_source"]["allow_build_image_reuse"] is False
    assert data["alerts"]["webhook_configured"] is True
    assert "enabled_categories" in data["alerts"]
    # URL 本身不能出现在导出里
    assert "secret-token" not in response.get_data(as_text=True)
    assert "webhook_url" not in data["alerts"]
    assert "registries" not in data


def test_import_applies_container_defaults(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "MAX_TIME", 3600)
    monkeypatch.setattr(config, "MIN_PORT", 20000)
    monkeypatch.setattr(config, "MAX_PORT", 30000)

    response = _client().post(
        "/api/v1/settings/import",
        json={
            "container_defaults": {
                "max_time": 1800,
                "min_port": 22000,
                "max_port": 23000,
                "memory_limit": "256m",
                "cpu_limit": 0.5,
                "cpu_shares": 512,
            },
        },
        headers=_headers(),
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert "容器默认值" in payload["data"]["applied"]
    assert config.MAX_TIME == 1800
    assert config.MIN_PORT == 22000


def test_import_keeps_going_after_invalid_section(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "MIN_PORT", 20000)
    monkeypatch.setattr(config, "MAX_PORT", 30000)
    monkeypatch.setattr(config, "IMAGE_SOURCE", None)

    response = _client().post(
        "/api/v1/settings/import",
        json={
            "container_defaults": {"min_port": 30000, "max_port": 20000},
            "image_source": {"image_source": "mirror.local"},
        },
        headers=_headers(),
    )

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["applied"] == ["镜像源"]
    assert any("容器默认值" in item for item in data["errors"])
    assert config.IMAGE_SOURCE == "mirror.local"


def test_import_rejects_empty_body(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    response = _client().post("/api/v1/settings/import", json={}, headers=_headers())
    assert response.status_code == 400
