"""第二轮整体审计修复项的回归测试（配额未知、请求头净化、资源上限）。"""
import pytest
from flask import Flask

import app as app_module
from config import config
from core.exceptions import ValidationError
from services.container.lifecycle import _extract_resource_limits
from utils.container_manager import ContainerManager


def _request_id_app():
    flask_app = Flask(__name__)
    app_module._register_request_id_hook(flask_app)

    @flask_app.route("/ping")
    def ping():
        from flask import g

        return {"request_id": g.request_id}

    return flask_app


def test_request_id_pattern_removes_crlf():
    """请求 ID 会进日志（可伪造日志行）和响应头，CRLF 必须被吃掉。"""
    assert app_module._UNSAFE_REQUEST_ID_CHARS.sub("", "abc\r\nX-Injected: 1") == "abcX-Injected1"


def test_request_id_strips_unsafe_chars():
    client = _request_id_app().test_client()
    resp = client.get("/ping", headers={"X-Request-Id": "abc def/ghi"})
    assert resp.headers["X-Request-Id"] == "abcdefghi"


def test_request_id_falls_back_when_header_is_all_unsafe():
    client = _request_id_app().test_client()
    resp = client.get("/ping", headers={"X-Request-Id": "!!!"})
    echoed = resp.headers.get("X-Request-Id", "")
    assert echoed and echoed.strip() and echoed != "!!!"


def test_memory_limit_rejects_malformed_value():
    with pytest.raises(ValidationError):
        _extract_resource_limits({"memory_limit": "512q"})
    with pytest.raises(ValidationError):
        _extract_resource_limits({"memory_limit": "-1g"})
    with pytest.raises(ValidationError):
        _extract_resource_limits({"memory_limit": "   "})


def test_memory_limit_accepts_common_units():
    assert _extract_resource_limits({"memory_limit": "512m"})["memory_limit"] == "512m"
    assert _extract_resource_limits({"memory_limit": "2G"})["memory_limit"] == "2G"
    assert _extract_resource_limits({"memory_limit": 1048576})["memory_limit"] == "1048576"


def test_memory_limit_rejects_absurd_size():
    with pytest.raises(ValidationError):
        _extract_resource_limits({"memory_limit": "9999g"})


def test_cpu_limit_rejects_zero_negative_and_absurd():
    with pytest.raises(ValidationError):
        _extract_resource_limits({"cpu_limit": 0})
    with pytest.raises(ValidationError):
        _extract_resource_limits({"cpu_limit": -1})
    with pytest.raises(ValidationError):
        _extract_resource_limits({"cpu_limit": 4096})
    assert _extract_resource_limits({"cpu_limit": 1.5})["cpu_limit"] == 1.5


@pytest.mark.parametrize("shared_quota", [True, False])
def test_unknown_managed_count_refuses_creation(monkeypatch, shared_quota):
    """查不出真实占用时必须拒绝，绝不能当成 0 放行。"""
    monkeypatch.setattr(config, "ENABLE_SHARED_QUOTA", shared_quota)
    monkeypatch.setattr(ContainerManager, "_docker_managed_count", staticmethod(lambda: -1))
    manager = ContainerManager()
    assert manager.check_and_reserve(100, slots=1) is False


def test_known_managed_count_still_reserves(monkeypatch):
    monkeypatch.setattr(config, "ENABLE_SHARED_QUOTA", False)
    monkeypatch.setattr(ContainerManager, "_docker_managed_count", staticmethod(lambda: 0))
    manager = ContainerManager()
    assert manager.check_and_reserve(100, slots=1) is True


def test_frp_admin_ip_rejects_url_like_value():
    from utils.frp_settings import parse_frp_settings_update

    error, _ = parse_frp_settings_update({"admin_ip": "http://evil.example.com/hook"})
    assert error and "主机名或 IP" in error

    error, updates = parse_frp_settings_update({"admin_ip": "frpc"})
    assert error is None and updates["admin_ip"] == "frpc"


def test_compose_external_network_must_be_managed():
    """external 网络不能把靶机接进宿主机上任意既有网络。"""
    from unittest.mock import MagicMock

    from core.exceptions import NetworkProvisionError
    from services.container.network_pool import ensure_compose_networks

    unmanaged = MagicMock()
    unmanaged.name = "hostnet"
    unmanaged.attrs = {"Labels": {}}
    client = MagicMock()
    client.networks.list.return_value = [unmanaged]
    with pytest.raises(NetworkProvisionError):
        ensure_compose_networks(client, {"networks": {"ext": {"external": True}}}, "proj")

    managed = MagicMock()
    managed.name = "proj_net"
    managed.attrs = {"Labels": {"moegate.managed": "true"}}
    client.networks.list.return_value = [managed]
    mapping, created = ensure_compose_networks(
        client,
        {"networks": {"ext": {"external": True, "name": "proj_net"}}},
        "proj",
    )
    assert mapping == {"ext": "proj_net"}
    assert created == []


def test_cleanup_existing_container_swallows_api_error():
    """清理是尽力而为，Docker 报错不该伪装成创建失败。"""
    from unittest.mock import MagicMock

    import docker

    from services.container.container_create import cleanup_existing_container

    existing = MagicMock()
    existing.attrs = {"Config": {"Labels": {"moegate.managed": "true"}}}
    existing.stop.side_effect = docker.errors.APIError("conflict")

    client = MagicMock()
    client.containers.get.return_value = existing

    cleanup_existing_container(client, "demo")  # 不应抛出
