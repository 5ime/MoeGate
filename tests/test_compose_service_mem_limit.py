"""Compose 按 service 设置内存上限（mem_limit）。"""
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
    # 请求传了 memory_limit 时优先用请求值
    assert _resolve_service_resource_limits({"mem_limit": "768m"}, "nacos", base) == {
        "memory_limit": "1024m",
        "cpu_limit": 1.0,
        "cpu_shares": 512,
    }
    # 请求未传 memory_limit 时用 compose 里的 mem_limit
    assert _resolve_service_resource_limits({"mem_limit": "768m"}, "nacos", {"cpu_limit": 1.0}) == {
        "memory_limit": "768m",
        "cpu_limit": 1.0,
    }
    # 两边都没有时不填，交给容器创建时的平台默认值
    assert _resolve_service_resource_limits({"image": "redis:6"}, "cache", {"cpu_limit": 1.0}) == {
        "cpu_limit": 1.0
    }
    assert _resolve_service_resource_limits({"image": "redis:6"}, "cache", base) == base
    assert base["memory_limit"] == "1024m"


def test_resolve_service_resource_limits_accepts_bytes_and_units():
    assert _resolve_service_resource_limits({"mem_limit": 134217728}, "small", None) == {
        "memory_limit": "134217728"
    }
    assert _resolve_service_resource_limits({"mem_limit": "1.5g"}, "big", None) == {
        "memory_limit": "1.5g"
    }
    assert _resolve_service_resource_limits({"mem_limit": "  "}, "x", {"memory_limit": "1g"}) == {
        "memory_limit": "1g"
    }
    assert _resolve_service_resource_limits({"mem_limit": None}, "x", None) == {}


@pytest.mark.parametrize("bad", ["512q", "-1g", "9999g", 1.5e12, True])
def test_resolve_service_resource_limits_rejects_bad_value(bad):
    with pytest.raises(ValidationError, match="mem_limit"):
        _resolve_service_resource_limits({"mem_limit": bad}, "nacos", {"memory_limit": "1024m"})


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


def test_iter_compose_start_request_memory_overrides_compose(tmp_path, monkeypatch):
    compose_path = tmp_path / "docker-compose.yml"
    compose_path.write_text(
        "services:\n"
        "  db:\n"
        "    image: redis:6\n"
        "    mem_limit: 128m\n"
        "  web:\n"
        "    image: nginx:1.25\n",
        encoding="utf-8",
    )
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
            resource_limits={"memory_limit": "1024m", "cpu_limit": 1.0},
            app_config=app_config,
        )
    )
    assert captured["db"] == {"memory_limit": "1024m", "cpu_limit": 1.0}
    assert captured["web"] == {"memory_limit": "1024m", "cpu_limit": 1.0}
    assert isinstance(result[-1], list) and len(result[-1]) == 2


def test_iter_compose_start_uses_service_mem_limit_when_request_omits_memory(tmp_path, monkeypatch):
    compose_path = tmp_path / "docker-compose.yml"
    compose_path.write_text(
        "services:\n"
        "  db:\n"
        "    image: redis:6\n"
        "    mem_limit: 128m\n"
        "  web:\n"
        "    image: nginx:1.25\n",
        encoding="utf-8",
    )
    captured = {}

    def fake_create(service, app_config=None, resource_limits=None, max_time=None, creation_meta=None):
        captured[service["_compose_service_name"]] = dict(resource_limits or {})
        container = MagicMock()
        container.id = "cid-" + service["_compose_service_name"]
        return container

    app_config = _patch_compose_env(monkeypatch, fake_create)
    list(_iter_compose_start(str(compose_path), "uid-2", 3600, {}, app_config=app_config))
    assert captured["db"] == {"memory_limit": "128m"}
    assert captured["web"] == {}


def test_iter_compose_start_rejects_bad_service_mem_limit_before_creating(tmp_path, monkeypatch):
    compose_path = tmp_path / "docker-compose.yml"
    compose_path.write_text(
        "services:\n"
        "  db:\n"
        "    image: redis:6\n"
        "  web:\n"
        "    image: nginx:1.25\n"
        "    mem_limit: 9999g\n",
        encoding="utf-8",
    )
    created = []
    app_config = _patch_compose_env(
        monkeypatch, lambda *a, **k: created.append(1) or MagicMock()
    )
    with pytest.raises(ValidationError, match="web.*mem_limit"):
        list(
            _iter_compose_start(
                str(compose_path),
                "uid-3",
                3600,
                {},
                resource_limits={"memory_limit": "1024m"},
                app_config=app_config,
            )
        )
    assert created == []
