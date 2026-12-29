"""Compose 按 service 设置资源上限（mem_limit / cpus / cpu_shares）。"""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from core.exceptions import ValidationError
from services.container.compose import (
    _iter_compose_start,
    _resolve_service_resource_limits,
)


def test_resolve_service_resource_limits_priority():
    base = {"memory_limit": "1024m", "cpu_limit": 1.0, "cpu_shares": 512}
    service = {"mem_limit": "768m", "cpus": 0.5, "cpu_shares": 256}
    # 请求传了的字段优先用请求值
    assert _resolve_service_resource_limits(service, "nacos", base) == base
    # 请求未传的字段用 compose 里的值
    assert _resolve_service_resource_limits(service, "nacos", {}) == {
        "memory_limit": "768m",
        "cpu_limit": 0.5,
        "cpu_shares": 256,
    }
    assert _resolve_service_resource_limits(service, "nacos", {"cpu_limit": 2.0}) == {
        "memory_limit": "768m",
        "cpu_limit": 2.0,
        "cpu_shares": 256,
    }
    # 两边都没有时不填，交给容器创建时的平台默认值
    assert _resolve_service_resource_limits({"image": "redis:6"}, "cache", {}) == {}
    assert _resolve_service_resource_limits({"image": "redis:6"}, "cache", base) == base
    assert base["memory_limit"] == "1024m"


def test_resolve_service_resource_limits_accepts_bytes_and_units():
    assert _resolve_service_resource_limits({"mem_limit": 134217728}, "small", None) == {
        "memory_limit": "134217728"
    }
    assert _resolve_service_resource_limits({"mem_limit": "1.5g"}, "big", None) == {
        "memory_limit": "1.5g"
    }
    assert _resolve_service_resource_limits({"cpus": "1.5"}, "big", None) == {"cpu_limit": 1.5}
    # 空串 / 纯空白按“未声明”处理
    assert _resolve_service_resource_limits(
        {"mem_limit": "  ", "cpus": " ", "cpu_shares": ""}, "x", {"memory_limit": "1g"}
    ) == {"memory_limit": "1g"}
    assert _resolve_service_resource_limits(
        {"mem_limit": None, "cpus": None, "cpu_shares": None}, "x", None
    ) == {}


@pytest.mark.parametrize("bad", ["512q", "-1g", "9999g", 1.5e12, True])
def test_resolve_service_resource_limits_rejects_bad_mem_limit(bad):
    with pytest.raises(ValidationError, match="mem_limit"):
        _resolve_service_resource_limits({"mem_limit": bad}, "nacos", {"memory_limit": "1024m"})


@pytest.mark.parametrize("bad", ["abc", 0, -1, 65, True])
def test_resolve_service_resource_limits_rejects_bad_cpus(bad):
    with pytest.raises(ValidationError, match="cpus"):
        _resolve_service_resource_limits({"cpus": bad}, "nacos", {"cpu_limit": 1.0})


@pytest.mark.parametrize("bad", ["abc", -1, 1.5, True])
def test_resolve_service_resource_limits_rejects_bad_cpu_shares(bad):
    with pytest.raises(ValidationError, match="cpu_shares"):
        _resolve_service_resource_limits({"cpu_shares": bad}, "nacos", {"cpu_shares": 512})


def _patch_compose_env(monkeypatch, fake_create):
    manager = MagicMock()
    manager.get_all_containers.return_value = {}
    monkeypatch.setattr("services.container.compose.ensure_client", lambda: MagicMock())
    monkeypatch.setattr("services.container.compose.get_container_manager", lambda: manager)
    monkeypatch.setattr(
        "services.container.compose._ensure_compose_networks",
        lambda **_kwargs: ({}, []),
    )
    monkeypatch.setattr("services.container.compose.create_container_from_service", fake_create)
    monkeypatch.setattr("services.container.compose._wait_service_running", lambda *_a, **_k: None)
    monkeypatch.setattr("services.container.compose.get_container_info", lambda _c: {})
    return SimpleNamespace(MIN_PORT=20000, MAX_PORT=30000, COMPOSE_DEPENDENCY_WAIT_SEC=0)


def _write_compose(path):
    path.write_text(
        "services:\n"
        "  db:\n"
        "    image: redis:6\n"
        "    mem_limit: 128m\n"
        "    cpus: 0.5\n"
        "    cpu_shares: 256\n"
        "  web:\n"
        "    image: nginx:1.25\n",
        encoding="utf-8",
    )


def test_iter_compose_start_request_limits_override_compose(tmp_path, monkeypatch):
    compose_path = tmp_path / "docker-compose.yml"
    _write_compose(compose_path)
    captured = {}

    def fake_create(service, app_config=None, resource_limits=None, max_time=None, creation_meta=None):
        captured[service["_compose_service_name"]] = dict(resource_limits or {})
        container = MagicMock()
        container.id = "cid-" + service["_compose_service_name"]
        return container

    app_config = _patch_compose_env(monkeypatch, fake_create)
    result = list(
        _iter_compose_start(
            str(compose_path),
            "uid-1",
            3600,
            {},
            resource_limits={"memory_limit": "1024m", "cpu_limit": 1.0, "cpu_shares": 512},
            app_config=app_config,
        )
    )
    expected = {"memory_limit": "1024m", "cpu_limit": 1.0, "cpu_shares": 512}
    assert captured["db"] == expected
    assert captured["web"] == expected
    assert isinstance(result[-1], list) and len(result[-1]) == 2


def test_iter_compose_start_uses_service_limits_when_request_omits_them(tmp_path, monkeypatch):
    compose_path = tmp_path / "docker-compose.yml"
    _write_compose(compose_path)
    captured = {}

    def fake_create(service, app_config=None, resource_limits=None, max_time=None, creation_meta=None):
        captured[service["_compose_service_name"]] = dict(resource_limits or {})
        container = MagicMock()
        container.id = "cid-" + service["_compose_service_name"]
        return container

    app_config = _patch_compose_env(monkeypatch, fake_create)
    list(_iter_compose_start(str(compose_path), "uid-2", 3600, {}, app_config=app_config))
    assert captured["db"] == {"memory_limit": "128m", "cpu_limit": 0.5, "cpu_shares": 256}
    assert captured["web"] == {}


def test_iter_compose_start_rejects_bad_service_limits_before_creating(tmp_path, monkeypatch):
    compose_path = tmp_path / "docker-compose.yml"
    compose_path.write_text(
        "services:\n"
        "  db:\n"
        "    image: redis:6\n"
        "  web:\n"
        "    image: nginx:1.25\n"
        "    cpus: 9999\n",
        encoding="utf-8",
    )
    created = []
    app_config = _patch_compose_env(
        monkeypatch, lambda *a, **k: created.append(1) or MagicMock()
    )
    with pytest.raises(ValidationError, match="web.*cpus"):
        list(
            _iter_compose_start(
                str(compose_path),
                "uid-3",
                3600,
                {},
                resource_limits={"cpu_limit": 1.0},
                app_config=app_config,
            )
        )
    assert created == []
