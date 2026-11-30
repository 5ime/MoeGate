"""2026-06-22 安全审计修复回归测试。"""
import os
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from config import config
from core.exceptions import ImageBuildError, ValidationError
from services.container.compose import _resolve_and_validate_compose_build
from services.container.lifecycle import extract_and_validate_data
from services.network import assert_managed_network


def _app_config(**overrides):
    defaults = {
        "MAX_TIME": 3600,
        "MIN_PORT": 20000,
        "MAX_PORT": 30000,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


@pytest.fixture
def allowed_base(tmp_path, monkeypatch):
    base_dir = tmp_path / "containers"
    project_dir = base_dir / "project"
    project_dir.mkdir(parents=True)
    (project_dir / "Dockerfile").write_text("FROM alpine", encoding="utf-8")
    monkeypatch.setattr(config, "ALLOWED_BASE_DIR", str(base_dir))
    monkeypatch.setattr(config, "DEBUG", True)
    return base_dir, project_dir


def test_compose_build_path_rejects_absolute_outside_base(allowed_base):
    base_dir, project_dir = allowed_base
    compose_path = str(project_dir / "docker-compose.yml")
    # 使用真实存在、且在允许目录外的绝对路径，避免 Windows 上 /etc 不存在导致误判
    outside = base_dir.parent / "outside_abs"
    outside.mkdir(exist_ok=True)

    with pytest.raises(ImageBuildError, match=r"敏感目录|允许的?目录"):
        _resolve_and_validate_compose_build(compose_path, str(outside))


def test_compose_build_path_rejects_parent_traversal(allowed_base):
    base_dir, project_dir = allowed_base
    compose_path = str(project_dir / "docker-compose.yml")
    outside_dir = base_dir.parent / "outside"
    outside_dir.mkdir(exist_ok=True)

    with pytest.raises(ImageBuildError, match=r"允许的?目录|路径不存在"):
        _resolve_and_validate_compose_build(compose_path, "../../../outside")


def test_compose_build_path_accepts_relative_inside_base(allowed_base):
    base_dir, project_dir = allowed_base
    compose_path = str(project_dir / "docker-compose.yml")

    resolved, _dockerfile = _resolve_and_validate_compose_build(compose_path, ".")
    assert resolved == os.path.realpath(project_dir)
    assert _dockerfile is None


def test_compose_build_path_supports_context_dict(allowed_base):
    base_dir, project_dir = allowed_base
    compose_path = str(project_dir / "docker-compose.yml")

    resolved, dockerfile = _resolve_and_validate_compose_build(
        compose_path,
        {"context": ".", "dockerfile": "Dockerfile"},
    )
    assert resolved == os.path.realpath(project_dir)
    assert dockerfile == "Dockerfile"


def test_extract_and_validate_data_rejects_excessive_max_time():
    with pytest.raises(ValidationError, match="max_time 不能超过"):
        extract_and_validate_data(
            {"image": "nginx:latest", "max_time": 999999},
            app_config=_app_config(MAX_TIME=3600),
        )


def test_extract_and_validate_data_rejects_non_positive_max_time():
    with pytest.raises(ValidationError, match="max_time 必须大于 0"):
        extract_and_validate_data(
            {"image": "nginx:latest", "max_time": 0},
            app_config=_app_config(MAX_TIME=3600),
        )


def test_extract_and_validate_data_accepts_default_max_time():
    params = extract_and_validate_data(
        {"image": "nginx:latest"},
        app_config=_app_config(MAX_TIME=3600),
    )
    assert params["max_time"] == 3600


@patch("services.network.ensure_client")
def test_assert_managed_network_rejects_host(mock_ensure_client):
    with pytest.raises(ValidationError, match="保留名称"):
        assert_managed_network("host")
    mock_ensure_client.assert_not_called()


@patch("services.network.ensure_client")
def test_assert_managed_network_rejects_unmanaged(mock_ensure_client):
    fake_client = MagicMock()
    fake_client.networks.get.side_effect = Exception("not found")
    fake_client.networks.list.return_value = []
    mock_ensure_client.return_value = fake_client

    with pytest.raises(ValidationError, match="非受管网络"):
        assert_managed_network("external-net")


@patch("services.network.ensure_client")
def test_assert_managed_network_accepts_managed(mock_ensure_client):
    fake_network = MagicMock()
    fake_network.name = "moegate-team-a"
    fake_network.attrs = {"Labels": {"moegate.managed": "true"}}

    fake_client = MagicMock()
    fake_client.networks.get.return_value = fake_network
    mock_ensure_client.return_value = fake_client

    assert assert_managed_network("moegate-team-a") == "moegate-team-a"


def test_extract_env_rejects_too_many_keys():
    env = {f"K{i}": "v" for i in range(10)}
    with pytest.raises(ValidationError, match="键数量"):
        extract_and_validate_data(
            {"image": "nginx:latest", "env": env},
            app_config=_app_config(MAX_CONTAINER_ENV_KEYS=5),
        )


def test_extract_env_rejects_oversized_value():
    with pytest.raises(ValidationError, match="值长度"):
        extract_and_validate_data(
            {"image": "nginx:latest", "env": {"FLAG": "x" * 20}},
            app_config=_app_config(MAX_CONTAINER_ENV_VALUE_LEN=8),
        )


def test_get_client_ip_ignores_forwarded_headers_from_untrusted_proxy(monkeypatch):
    from flask import Flask

    from middleware.ip import get_client_ip

    monkeypatch.setattr(config, "TRUST_PROXY_HEADERS", True)
    monkeypatch.setattr(config, "TRUSTED_PROXY_NETWORKS", [])

    app = Flask(__name__)
    with app.test_request_context(
        "/",
        environ_overrides={"REMOTE_ADDR": "203.0.113.10"},
        headers={"X-Forwarded-For": "10.0.0.99"},
    ):
        assert get_client_ip() == "203.0.113.10"


def test_get_client_ip_uses_forwarded_headers_from_trusted_proxy(monkeypatch):
    import ipaddress

    from flask import Flask

    from middleware.ip import get_client_ip

    monkeypatch.setattr(config, "TRUST_PROXY_HEADERS", True)
    monkeypatch.setattr(
        config,
        "TRUSTED_PROXY_NETWORKS",
        [ipaddress.ip_network("10.0.0.0/8")],
    )

    app = Flask(__name__)
    with app.test_request_context(
        "/",
        environ_overrides={"REMOTE_ADDR": "10.0.0.1"},
        headers={"X-Forwarded-For": "198.51.100.20"},
    ):
        assert get_client_ip() == "198.51.100.20"


def test_auth_guard_blocks_after_repeated_failures(monkeypatch):
    from middleware.auth_guard import (
        clear_auth_failures,
        is_auth_failure_blocked,
        record_auth_failure,
    )

    monkeypatch.setattr(config, "AUTH_FAILURE_LIMIT_PER_MIN", 3)
    ip = "198.51.100.50"
    clear_auth_failures(ip)
    assert not is_auth_failure_blocked(ip)
    record_auth_failure(ip)
    record_auth_failure(ip)
    assert not is_auth_failure_blocked(ip)
    record_auth_failure(ip)
    assert is_auth_failure_blocked(ip)


def test_validate_runtime_quota_ceiling_rejects_increase(monkeypatch):
    from utils.runtime_config import validate_runtime_quota_ceiling

    monkeypatch.setattr(config, "LOCK_RUNTIME_QUOTA_TO_BOOT", True)
    monkeypatch.setattr(
        "services.runtime_store.get_boot_snapshot",
        lambda: {"MAX_CONTAINERS": 30, "MAX_RENEW_TIMES": 3},
    )
    assert validate_runtime_quota_ceiling("max_containers", 50, "MAX_CONTAINERS") is not None
    assert validate_runtime_quota_ceiling("max_renew_times", 10, "MAX_RENEW_TIMES") is not None
    assert validate_runtime_quota_ceiling("max_containers", 20, "MAX_CONTAINERS") is None
