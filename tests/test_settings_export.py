"""配置导出/导入：不泄漏凭证，按段落独立生效。"""

from flask import Flask

from config import config
from routes.system_alerts import bp as system_alerts_bp
from routes.system_settings import bp as system_settings_bp
from routes.system_status import bp as system_status_bp


def _client():
    # 避免 `from tests.conftest`：本机若装了同名 site-packages.tests 会撞包
    app = Flask(__name__)
    app.register_blueprint(system_status_bp)
    app.register_blueprint(system_settings_bp)
    app.register_blueprint(system_alerts_bp)
    return app.test_client()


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

    assert data["schema"] == 2
    assert data["image_source"]["image_source"] == "mirror.local"
    assert data["image_source"]["allow_build_image_reuse"] is False
    assert data["alerts"]["webhook_configured"] is True
    assert "enabled_categories" in data["alerts"]
    assert "traffic_capture" in data
    assert "compose_policy" in data
    assert "security_limits" in data
    assert "frp" in data
    assert "admin_password" not in data["frp"]
    assert "storage_ready" not in data["traffic_capture"]
    # URL 本身不能出现在导出里
    assert "secret-token" not in response.get_data(as_text=True)
    assert "webhook_url" not in data["alerts"]
    assert "registries" not in data


def test_import_applies_ops_sections(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "COMPOSE_POLICY", "ctf")
    monkeypatch.setattr(config, "COMPOSE_DEPENDENCY_WAIT_SEC", 20)
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MIN", 60)
    monkeypatch.setattr(config, "ENABLE_FRP", False)
    monkeypatch.setattr(config, "FRP_SERVER_ADDR", "old.example")
    monkeypatch.setattr(config, "FRP_ADMIN_PASSWORD", "keep-secret")

    response = _client().post(
        "/api/v1/settings/import",
        json={
            "compose_policy": {
                "policy": "strict",
                "unsupported": "error",
                "dependency_wait_sec": 15,
            },
            "security_limits": {
                "rate_limit_per_min": 120,
                "auth_failure_limit_per_min": 20,
                "session_ttl_sec": 3600,
            },
            "frp": {
                "enabled": True,
                "server_addr": "frp.new.example",
                "server_port": 7000,
                "admin_port": 7400,
                "admin_password": "",
                "admin_password_set": True,
            },
        },
        headers=_headers(),
    )

    assert response.status_code == 200
    applied = response.get_json()["data"]["applied"]
    assert "Compose 策略" in applied
    assert "限流与会话" in applied
    assert "FRP" in applied
    assert config.COMPOSE_POLICY == "strict"
    assert config.COMPOSE_DEPENDENCY_WAIT_SEC == 15
    assert config.RATE_LIMIT_PER_MIN == 120
    assert config.ENABLE_FRP is True
    assert config.FRP_SERVER_ADDR == "frp.new.example"
    # 导出/导入不得清空已有 FRP 管理密码
    assert config.FRP_ADMIN_PASSWORD == "keep-secret"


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
