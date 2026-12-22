"""2026-06-06 审计报告 P1 项回归测试。"""
import json

import pytest
import yaml
from flask import Flask, g

import routes.containers as containers_route
import routes.images as images_route
from config import config
from core.exceptions import ManagedEntityNotFoundError, ValidationError
from middleware.validation import validate_json
from routes.containers import bp as containers_bp
from routes.images import bp as images_bp
from routes.system_alerts import bp as system_alerts_bp
from routes.system_settings import bp as system_settings_bp
from routes.system_status import bp as system_status_bp
from services.container.compose_env import apply_compose_service_env
from services.container.lifecycle import _creation_slot_count, extract_and_validate_data
from services.container.operations import stop_any


def _auth_headers():
    return {"X-API-Key": "unit-test-key"}


def test_sse_container_stream_hides_internal_exception(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "SSE_MAX_LOG_EVENTS", 100)
    monkeypatch.setattr(config, "SSE_MAX_LOG_LINE_LENGTH", 2000)

    def _boom(_dto, app_config=None):
        raise RuntimeError("docker socket secret path /var/run/docker.sock")
        yield  # pragma: no cover

    monkeypatch.setattr(containers_route, "start_container_streaming", _boom)

    app = Flask(__name__)
    app.register_blueprint(containers_bp)
    with app.test_client() as client:
        response = client.post("/api/v1/containers/stream", json={"image": "x"}, headers=_auth_headers())
        payload = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "docker.sock" not in payload
    assert "流式操作失败" in payload


def test_sse_image_pull_stream_hides_internal_exception(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "SSE_MAX_LOG_EVENTS", 100)
    monkeypatch.setattr(config, "SSE_MAX_LOG_LINE_LENGTH", 2000)

    def _boom(_image, app_config=None):
        raise RuntimeError("registry.internal:5000 connection refused")
        yield  # pragma: no cover

    monkeypatch.setattr(images_route, "pull_image_streaming", _boom)

    app = Flask(__name__)
    app.register_blueprint(images_bp)
    with app.test_client() as client:
        response = client.post("/api/v1/images/pull/stream", json={"image": "x"}, headers=_auth_headers())
        payload = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "registry.internal" not in payload
    assert "流式操作失败" in payload


def test_validate_json_rejects_oversized_json_body():
    app = Flask(__name__)

    @app.route("/test", methods=["POST"])
    @validate_json(max_size=64)
    def test_route():
        return {"json": g.json}

    large_payload = {"data": "x" * 128}
    body = json.dumps(large_payload).encode("utf-8")

    with app.test_client() as client:
        response = client.post("/test", data=body, content_type="application/json")

    assert response.status_code == 413


def test_validate_json_rejects_large_body_when_content_length_missing():
    from unittest.mock import patch

    app = Flask(__name__)
    reached_handler = []

    @app.route("/test", methods=["POST"])
    @validate_json(max_size=64)
    def test_route():
        reached_handler.append(True)
        return {"json": g.json}

    body = json.dumps({"data": "x" * 128}).encode("utf-8")

    with app.test_request_context(
        "/test",
        method="POST",
        content_type="application/json",
    ):
        from flask import request

        request.environ.pop("CONTENT_LENGTH", None)
        with patch.object(request, "get_data", return_value=body):
            response = app.full_dispatch_request()

    assert response.status_code == 413
    assert not reached_handler


def test_update_webui_settings_rejects_max_containers_exceeding_port_pool(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")
    monkeypatch.setattr(config, "MIN_PORT", 20000)
    monkeypatch.setattr(config, "MAX_PORT", 20010)
    monkeypatch.setattr(config, "MAX_CONTAINERS", 5)
    monkeypatch.setattr(config, "MAX_RENEW_TIMES", 3)
    monkeypatch.setattr(config, "WEBUI_POLL_INTERVAL_SEC", 30)

    app = Flask(__name__)
    app.register_blueprint(system_status_bp)
    app.register_blueprint(system_settings_bp)
    app.register_blueprint(system_alerts_bp)
    with app.test_client() as client:
        response = client.put(
            "/api/v1/settings/webui",
            json={
                "api_base": "",
                "poll_interval_sec": 30,
                "max_containers": 20,
                "max_renew_times": 3,
            },
            headers=_auth_headers(),
        )

    assert response.status_code == 400
    assert "端口范围" in response.get_json()["msg"]


def test_update_networking_settings_uses_runtime_validation(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "unit-test-key")

    app = Flask(__name__)
    app.register_blueprint(system_status_bp)
    app.register_blueprint(system_settings_bp)
    app.register_blueprint(system_alerts_bp)
    with app.test_client() as client:
        response = client.put(
            "/api/v1/settings/networking",
            json={
                "compose_managed_subnet_pool": "172.30.0.0/16",
                "compose_managed_subnet_prefix": 8,
            },
            headers=_auth_headers(),
        )

    assert response.status_code == 400
    assert "compose_managed_subnet_prefix" in response.get_json()["msg"]


def test_validate_runtime_max_containers():
    from utils.runtime_config import validate_runtime_max_containers

    assert validate_runtime_max_containers(5, 20000, 20010) is None
    err = validate_runtime_max_containers(20, 20000, 20010)
    assert err and "端口范围" in err
    assert validate_runtime_max_containers(0, 20000, 30000) is not None
    assert validate_runtime_max_containers(1001, 20000, 30000) is not None


def test_validate_runtime_compose_subnet():
    from utils.runtime_config import validate_runtime_compose_subnet

    pool, err = validate_runtime_compose_subnet("172.30.0.0/16", 24)
    assert err is None
    assert pool == "172.30.0.0/16"

    pool, err = validate_runtime_compose_subnet("not-a-network", 24)
    assert pool is None
    assert err


def test_app_adds_security_headers(monkeypatch):
    from app import create_app

    monkeypatch.setattr(config, "DEBUG", False)
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as client:
        response = client.get("/healthz")
    assert response.headers.get("X-Content-Type-Options") == "nosniff"
    assert response.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert response.headers.get("Content-Security-Policy")


def test_extract_and_validate_data_clamps_port_range(monkeypatch):
    monkeypatch.setattr(config, "MIN_PORT", 20000)
    monkeypatch.setattr(config, "MAX_PORT", 30000)
    monkeypatch.setattr(config, "MAX_TIME", 3600)
    monkeypatch.setattr(config, "MAX_CONTAINER_ENV_KEYS", 64)
    monkeypatch.setattr(config, "MAX_CONTAINER_ENV_VALUE_LEN", 4096)

    result = extract_and_validate_data(
        {"image": "nginx:latest", "min_port": 80, "max_port": 65535},
    )
    assert result["min_port"] == 20000
    assert result["max_port"] == 30000


def test_apply_compose_service_env_rejects_unresolved_vars():
    service = {"environment": {"FLAG": "${MISSING_VAR}"}}
    with pytest.raises(ValidationError, match="未能解析"):
        apply_compose_service_env(service, {}, service_name="web")


def test_stop_any_raises_for_unknown_entity(monkeypatch):
    monkeypatch.setattr(
        "services.container.operations._find_compose_project_containers",
        lambda _entity_id: [],
    )
    monkeypatch.setattr(
        "services.container.operations.get_compose_project_cleanup_task_status",
        lambda _entity_id: {"status": "not_found"},
    )
    monkeypatch.setattr(
        "services.container.operations._resolve_managed_container",
        lambda _entity_id: None,
    )
    monkeypatch.setattr(
        "services.container.operations.get_destroy_task_status",
        lambda _entity_id: {"status": "not_found"},
    )
    with pytest.raises(ManagedEntityNotFoundError):
        stop_any({"id": "00000000-0000-4000-8000-000000000000"})


def test_creation_slot_count_uses_service_count(tmp_path, monkeypatch):
    base_dir = tmp_path / "containers"
    project_dir = base_dir / "multi"
    project_dir.mkdir(parents=True)
    compose_file = project_dir / "docker-compose.yml"
    compose_file.write_text(
        yaml.safe_dump(
            {
                "services": {
                    "web": {"image": "nginx:latest"},
                    "db": {"image": "mysql:8"},
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "ALLOWED_BASE_DIR", str(base_dir))
    monkeypatch.setattr(config, "DEBUG", True)

    params = {
        "source_mode": "path",
        "path": str(project_dir),
    }
    assert _creation_slot_count(params) == 2


def test_check_port_available_uses_bind():
    import socket
    from unittest.mock import patch

    from utils import port_utils

    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("0.0.0.0", 0))
    bound_port = probe.getsockname()[1]
    try:
        assert port_utils._check_port_available(bound_port) is False
    finally:
        probe.close()

    with patch.object(port_utils.socket.socket, "bind", side_effect=OSError("busy")):
        assert port_utils._check_port_available(39999) is False


def test_shared_quota_store_reserve_and_release(tmp_path, monkeypatch):
    from utils.quota_store import SharedQuotaStore

    store = SharedQuotaStore(str(tmp_path))
    first = store.try_reserve(slots=2, max_containers=3, managed_count=1)
    assert first
    second = store.try_reserve(slots=2, max_containers=3, managed_count=1)
    assert second is None
    # 失败回滚：不抬 floor，名额立刻可再抢
    store.release(first)
    retry = store.try_reserve(slots=2, max_containers=3, managed_count=1)
    assert retry
    # 落盘消费：抬高 floor，对端仍读到旧 managed_count=1 时不能再挤进去
    store.consume(retry)
    assert store.try_reserve(slots=1, max_containers=3, managed_count=1) is None
    # Docker 计数已追上（1+2=3）时 floor 不造成双重扣减，但仍满额
    assert store.try_reserve(slots=1, max_containers=3, managed_count=3) is None
    # 有空位时可以继续预留
    third = store.try_reserve(slots=1, max_containers=4, managed_count=3)
    assert third
    store.release(third)

    # 并发同 baseline 的 consume 必须累加 floor，不能卡在 +1
    a = store.try_reserve(slots=1, max_containers=10, managed_count=0)
    b = store.try_reserve(slots=1, max_containers=10, managed_count=0)
    assert a and b
    store.consume(a)
    store.consume(b)
    reservations, floor = store._load_state()
    assert store._pending_slots(reservations) == 0
    assert store._active_floor(floor) >= 2


def test_get_shared_quota_store_uses_allowed_base_dir(tmp_path, monkeypatch):
    """无参时必须用 ALLOWED_BASE_DIR，不能 abspath('') 落到 cwd。"""
    import utils.quota_store as quota_store
    from config import config

    quota_store.reset_shared_quota_store_for_tests()
    monkeypatch.setattr(config, "ALLOWED_BASE_DIR", str(tmp_path))
    cwd = tmp_path / "not-the-base"
    cwd.mkdir()
    monkeypatch.chdir(cwd)

    store = quota_store.get_shared_quota_store()
    assert store._dir == str(tmp_path / ".moegate")

    quota_store.reset_shared_quota_store_for_tests()
    store_empty = quota_store.get_shared_quota_store("")
    assert store_empty._dir == str(tmp_path / ".moegate")
    quota_store.reset_shared_quota_store_for_tests()


def test_collect_unsupported_compose_fields():
    from services.container.compose_policy import collect_unsupported_compose_fields

    warnings = collect_unsupported_compose_fields(
        {"web": {"image": "nginx", "network_mode": "host", "healthcheck": {"test": ["CMD", "true"]}}}
    )
    assert any("network_mode" in item for item in warnings)
    assert any("healthcheck" in item for item in warnings)
