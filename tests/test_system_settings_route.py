from config import config
from tests.conftest import create_system_test_client


def _create_client():
    return create_system_test_client()


def _auth_headers():
    return {"X-API-Key": "unit-test-key"}


def test_get_image_source_setting(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "IMAGE_SOURCE", "mirror.example.com/cache")
    monkeypatch.setattr(config, "ALLOW_BUILD_IMAGE_REUSE", False)

    client = _create_client()
    response = client.get("/api/v1/settings/image-source", headers=_auth_headers())

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["code"] == 200
    assert payload["data"]["image_source"] == "mirror.example.com/cache"
    assert payload["data"]["allow_build_image_reuse"] is False


def test_update_image_source_setting(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "IMAGE_SOURCE", None)
    monkeypatch.setattr(config, "ALLOW_BUILD_IMAGE_REUSE", True)

    client = _create_client()
    response = client.put(
        "/api/v1/settings/image-source",
        json={"image_source": "mirror.local", "allow_build_image_reuse": False},
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["code"] == 200
    assert payload["data"]["image_source"] == "mirror.local"
    assert payload["data"]["allow_build_image_reuse"] is False
    assert config.IMAGE_SOURCE == "mirror.local"
    assert config.ALLOW_BUILD_IMAGE_REUSE is False


def test_update_image_source_setting_can_clear(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "IMAGE_SOURCE", "mirror.local")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/image-source",
        json={"image_source": "   "},
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["code"] == 200
    assert payload["data"]["image_source"] == ""
    assert config.IMAGE_SOURCE is None


def test_update_image_source_reuse_only(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "IMAGE_SOURCE", "mirror.local")
    monkeypatch.setattr(config, "ALLOW_BUILD_IMAGE_REUSE", True)

    client = _create_client()
    response = client.put(
        "/api/v1/settings/image-source",
        json={"allow_build_image_reuse": False},
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["data"]["image_source"] == "mirror.local"
    assert payload["data"]["allow_build_image_reuse"] is False
    assert config.IMAGE_SOURCE == "mirror.local"
    assert config.ALLOW_BUILD_IMAGE_REUSE is False


def test_update_image_source_setting_rejects_non_string(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/image-source",
        json={"image_source": 123},
        headers=_auth_headers(),
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert payload["code"] == 400


def test_update_image_source_rejects_empty_body(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/image-source",
        json={},
        headers=_auth_headers(),
    )

    assert response.status_code == 400
    assert "没有可更新的字段" in response.get_json()["msg"]


def test_get_container_defaults_setting(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "MAX_TIME", 5400)
    monkeypatch.setattr(config, "MIN_PORT", 21000)
    monkeypatch.setattr(config, "MAX_PORT", 31000)
    monkeypatch.setattr(config, "CONTAINER_MEMORY_LIMIT", "768m")
    monkeypatch.setattr(config, "CONTAINER_CPU_LIMIT", 1.5)
    monkeypatch.setattr(config, "CONTAINER_CPU_SHARES", 1536)

    client = _create_client()
    response = client.get("/api/v1/settings/container-defaults", headers=_auth_headers())

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["code"] == 200
    assert payload["data"]["max_time"] == 5400
    assert payload["data"]["min_port"] == 21000
    assert payload["data"]["max_port"] == 31000
    assert payload["data"]["memory_limit"] == "768m"
    assert payload["data"]["cpu_limit"] == 1.5
    assert payload["data"]["cpu_shares"] == 1536


def test_update_container_defaults_setting(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "MAX_TIME", 3600)
    monkeypatch.setattr(config, "MIN_PORT", 20000)
    monkeypatch.setattr(config, "MAX_PORT", 30000)
    monkeypatch.setattr(config, "CONTAINER_MEMORY_LIMIT", "512m")
    monkeypatch.setattr(config, "CONTAINER_CPU_LIMIT", 1.0)
    monkeypatch.setattr(config, "CONTAINER_CPU_SHARES", 1024)

    client = _create_client()
    response = client.put(
        "/api/v1/settings/container-defaults",
        json={
            "max_time": 7200,
            "min_port": 21000,
            "max_port": 32000,
            "memory_limit": "1g",
            "cpu_limit": 2,
            "cpu_shares": 2048,
        },
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["code"] == 200
    assert payload["data"]["max_time"] == 7200
    assert payload["data"]["min_port"] == 21000
    assert payload["data"]["max_port"] == 32000
    assert payload["data"]["memory_limit"] == "1g"
    assert payload["data"]["cpu_limit"] == 2.0
    assert payload["data"]["cpu_shares"] == 2048
    assert config.MAX_TIME == 7200
    assert config.MIN_PORT == 21000
    assert config.MAX_PORT == 32000
    assert config.CONTAINER_MEMORY_LIMIT == "1g"


def test_update_container_defaults_can_clear_cpu_limit(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "CONTAINER_CPU_LIMIT", 1.5)

    client = _create_client()
    response = client.put(
        "/api/v1/settings/container-defaults",
        json={"cpu_limit": None},
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["data"]["cpu_limit"] is None
    assert config.CONTAINER_CPU_LIMIT is None


def test_update_container_defaults_rejects_inverted_port_range(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "MIN_PORT", 20000)
    monkeypatch.setattr(config, "MAX_PORT", 30000)

    client = _create_client()
    response = client.put(
        "/api/v1/settings/container-defaults",
        json={"min_port": 32000, "max_port": 31000},
        headers=_auth_headers(),
    )

    assert response.status_code == 400
    assert "min_port" in response.get_json()["msg"]


def test_update_container_defaults_rejects_bad_memory_limit(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/container-defaults",
        json={"memory_limit": "512mb!!"},
        headers=_auth_headers(),
    )

    assert response.status_code == 400
    assert "memory_limit" in response.get_json()["msg"]


def test_update_container_defaults_rejects_empty_body(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/container-defaults",
        json={},
        headers=_auth_headers(),
    )

    assert response.status_code == 400
    assert "没有可更新的字段" in response.get_json()["msg"]


def test_update_container_defaults_rejects_oversized_max_time(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/container-defaults",
        json={"max_time": 86400 * 8},
        headers=_auth_headers(),
    )

    assert response.status_code == 400
    assert "max_time" in response.get_json()["msg"]


def test_get_networking_settings(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "COMPOSE_MANAGED_SUBNET_POOL", "172.30.0.0/16")
    monkeypatch.setattr(config, "COMPOSE_MANAGED_SUBNET_PREFIX", 24)

    client = _create_client()
    response = client.get("/api/v1/settings/networking", headers=_auth_headers())

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["code"] == 200
    assert payload["data"]["compose_managed_subnet_pool"] == "172.30.0.0/16"
    assert payload["data"]["compose_managed_subnet_prefix"] == 24


def test_update_networking_settings(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "COMPOSE_MANAGED_SUBNET_POOL", "172.30.0.0/16")
    monkeypatch.setattr(config, "COMPOSE_MANAGED_SUBNET_PREFIX", 24)

    client = _create_client()
    response = client.put(
        "/api/v1/settings/networking",
        json={
            "compose_managed_subnet_pool": "172.29.0.9/16",
            "compose_managed_subnet_prefix": 23,
        },
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["code"] == 200
    assert payload["data"]["compose_managed_subnet_pool"] == "172.29.0.0/16"
    assert payload["data"]["compose_managed_subnet_prefix"] == 23
    assert config.COMPOSE_MANAGED_SUBNET_POOL == "172.29.0.0/16"
    assert config.COMPOSE_MANAGED_SUBNET_PREFIX == 23


def test_update_networking_settings_rejects_invalid_prefix(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/networking",
        json={
            "compose_managed_subnet_pool": "172.29.0.0/16",
            "compose_managed_subnet_prefix": 15,
        },
        headers=_auth_headers(),
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert payload["code"] == 400


def test_get_webui_settings(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "WEBUI_API_BASE", "http://127.0.0.1:8080")
    monkeypatch.setattr(config, "WEBUI_POLL_INTERVAL_SEC", 45)
    monkeypatch.setattr(config, "MAX_CONTAINERS", 36)
    monkeypatch.setattr(config, "MAX_RENEW_TIMES", 4)

    client = _create_client()
    response = client.get("/api/v1/settings/webui", headers=_auth_headers())

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["code"] == 200
    assert payload["data"]["api_base"] == "http://127.0.0.1:8080"
    assert payload["data"]["poll_interval_sec"] == 45
    assert payload["data"]["max_containers"] == 36
    assert payload["data"]["max_renew_times"] == 4


def test_update_webui_settings_rejects_quota_above_boot(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "WEBUI_API_BASE", None)
    monkeypatch.setattr(config, "WEBUI_POLL_INTERVAL_SEC", 30)
    monkeypatch.setattr(config, "MAX_CONTAINERS", 30)
    monkeypatch.setattr(config, "MAX_RENEW_TIMES", 3)
    monkeypatch.setattr(config, "LOCK_RUNTIME_QUOTA_TO_BOOT", True)
    monkeypatch.setattr(
        "services.runtime_store.get_boot_snapshot",
        lambda: {"MAX_CONTAINERS": 30, "MAX_RENEW_TIMES": 3},
    )

    client = _create_client()
    response = client.put(
        "/api/v1/settings/webui",
        json={
            "api_base": "",
            "poll_interval_sec": 30,
            "max_containers": 50,
            "max_renew_times": 3,
        },
        headers=_auth_headers(),
    )

    assert response.status_code == 400
    assert "启动配置上限" in response.get_json()["msg"]


def test_update_webui_settings(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "WEBUI_API_BASE", None)
    monkeypatch.setattr(config, "WEBUI_POLL_INTERVAL_SEC", 30)
    monkeypatch.setattr(config, "MAX_CONTAINERS", 30)
    monkeypatch.setattr(config, "MAX_RENEW_TIMES", 3)
    monkeypatch.setattr(config, "LOCK_RUNTIME_QUOTA_TO_BOOT", False)

    client = _create_client()
    response = client.put(
        "/api/v1/settings/webui",
        json={
            "api_base": "http://api.local",
            "poll_interval_sec": 60,
            "max_containers": 50,
            "max_renew_times": 5,
        },
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["code"] == 200
    assert payload["data"]["api_base"] == "http://api.local"
    assert payload["data"]["poll_interval_sec"] == 60
    assert payload["data"]["max_containers"] == 50
    assert payload["data"]["max_renew_times"] == 5
    assert config.WEBUI_API_BASE == "http://api.local"
    assert config.WEBUI_POLL_INTERVAL_SEC == 60
    assert config.MAX_CONTAINERS == 50
    assert config.MAX_RENEW_TIMES == 5


def test_update_webui_settings_without_limits(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "WEBUI_API_BASE", None)
    monkeypatch.setattr(config, "WEBUI_POLL_INTERVAL_SEC", 30)
    monkeypatch.setattr(config, "MAX_CONTAINERS", 33)
    monkeypatch.setattr(config, "MAX_RENEW_TIMES", 6)

    client = _create_client()
    response = client.put(
        "/api/v1/settings/webui",
        json={
            "api_base": "http://api.local",
            "poll_interval_sec": 25,
        },
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["code"] == 200
    assert payload["data"]["api_base"] == "http://api.local"
    assert payload["data"]["poll_interval_sec"] == 25
    assert payload["data"]["max_containers"] == 33
    assert payload["data"]["max_renew_times"] == 6


def test_update_webui_settings_rejects_invalid_poll(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/webui",
        json={"api_base": "", "poll_interval_sec": 0, "max_containers": 30, "max_renew_times": 3},
        headers=_auth_headers(),
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert payload["code"] == 400


def test_update_webui_settings_rejects_invalid_limits(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/webui",
        json={"api_base": "", "poll_interval_sec": 30, "max_containers": 0, "max_renew_times": -1},
        headers=_auth_headers(),
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert payload["code"] == 400

def test_get_traffic_capture_setting(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "ENABLE_TRAFFIC_CAPTURE", True)
    monkeypatch.setattr(config, "TRAFFIC_CAPTURE_DEFAULT", False)
    monkeypatch.setattr(config, "TRAFFIC_CAPTURE_RETENTION_HOURS", 72)
    monkeypatch.setattr(config, "TRAFFIC_CAPTURE_QUOTA_MB", 512)
    monkeypatch.setattr(config, "TRAFFIC_CAPTURE_FILTER", "not port 22")
    monkeypatch.setattr(config, "TRAFFIC_CAPTURE_VOLUME", "moegate-captures")

    client = _create_client()
    response = client.get("/api/v1/settings/traffic-capture", headers=_auth_headers())

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["enabled"] is True
    assert data["default_capture"] is False
    assert data["retention_hours"] == 72
    assert data["quota_mb"] == 512
    assert data["filter"] == "not port 22"
    assert data["storage_ready"] is True


def test_update_traffic_capture_setting(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "ENABLE_TRAFFIC_CAPTURE", False)
    monkeypatch.setattr(config, "TRAFFIC_CAPTURE_DEFAULT", False)
    monkeypatch.setattr(config, "TRAFFIC_CAPTURE_VOLUME", "moegate-captures")
    monkeypatch.setattr(config, "TRAFFIC_CAPTURE_HOST_DIR", None)

    client = _create_client()
    response = client.put(
        "/api/v1/settings/traffic-capture",
        json={
            "enabled": True,
            "default_capture": True,
            "retention_hours": 24,
            "quota_mb": 256,
            "filter": "port 80",
            "rotate_mb": 32,
            "max_files": 4,
        },
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    assert config.ENABLE_TRAFFIC_CAPTURE is True
    assert config.TRAFFIC_CAPTURE_DEFAULT is True
    assert config.TRAFFIC_CAPTURE_RETENTION_HOURS == 24
    assert config.TRAFFIC_CAPTURE_QUOTA_MB == 256
    assert config.TRAFFIC_CAPTURE_FILTER == "port 80"
    assert config.TRAFFIC_CAPTURE_ROTATE_MB == 32
    assert config.TRAFFIC_CAPTURE_MAX_FILES == 4


def test_update_traffic_capture_rejects_enable_without_storage(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "ENABLE_TRAFFIC_CAPTURE", False)
    monkeypatch.setattr(config, "TRAFFIC_CAPTURE_VOLUME", None)
    monkeypatch.setattr(config, "TRAFFIC_CAPTURE_HOST_DIR", None)

    client = _create_client()
    response = client.put(
        "/api/v1/settings/traffic-capture",
        json={"enabled": True},
        headers=_auth_headers(),
    )

    assert response.status_code == 400
    assert "TRAFFIC_CAPTURE" in response.get_json()["msg"]


def test_update_compose_policy_setting(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "COMPOSE_POLICY", "ctf")
    monkeypatch.setattr(config, "COMPOSE_UNSUPPORTED", "warn")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/compose-policy",
        json={"policy": "strict", "unsupported": "error"},
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["policy"] == "strict"
    assert data["unsupported"] == "error"
    assert config.COMPOSE_POLICY == "strict"
    assert config.COMPOSE_UNSUPPORTED == "error"


def test_update_compose_policy_rejects_invalid(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/compose-policy",
        json={"policy": "loose"},
        headers=_auth_headers(),
    )

    assert response.status_code == 400


def test_update_security_limits_setting(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MIN", 60)
    monkeypatch.setattr(config, "AUTH_FAILURE_LIMIT_PER_MIN", 10)
    monkeypatch.setattr(config, "API_SESSION_TTL_SEC", 86400)

    client = _create_client()
    response = client.put(
        "/api/v1/settings/security-limits",
        json={
            "rate_limit_per_min": 120,
            "auth_failure_limit_per_min": 5,
            "session_ttl_sec": 3600,
        },
        headers=_auth_headers(),
    )

    assert response.status_code == 200
    assert config.RATE_LIMIT_PER_MIN == 120
    assert config.AUTH_FAILURE_LIMIT_PER_MIN == 5
    assert config.API_SESSION_TTL_SEC == 3600


def test_update_security_limits_rejects_short_ttl(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    client = _create_client()
    response = client.put(
        "/api/v1/settings/security-limits",
        json={"session_ttl_sec": 30},
        headers=_auth_headers(),
    )

    assert response.status_code == 400
