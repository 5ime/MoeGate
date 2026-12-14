"""Compose SDK 编排：策略、volumes、depends_on 回归测试。"""
import hashlib
import os

import pytest

from config import config
from core.exceptions import ValidationError
from services.container.compose import _resolve_compose_service_image
from services.container.compose_policy import (
    collect_unsupported_compose_fields,
    order_compose_services,
    prepare_compose_services_policy,
)
from services.container.compose_volumes import resolve_compose_service_volumes
from services.container.container_create import build_container_create_kwargs


@pytest.fixture
def allowed_base(tmp_path, monkeypatch):
    base_dir = tmp_path / "containers"
    project_dir = base_dir / "project"
    data_dir = project_dir / "data"
    data_dir.mkdir(parents=True)
    (data_dir / "flag.txt").write_text("flag{test}", encoding="utf-8")
    monkeypatch.setattr(config, "ALLOWED_BASE_DIR", str(base_dir))
    monkeypatch.setattr(config, "DEBUG", True)
    return base_dir, project_dir


def test_compose_default_image_is_leaf_service_and_path_hash(allowed_base):
    base_dir, _project_dir = allowed_base
    compose_path = str(base_dir / "vulhub" / "CVE-2026-33032" / "docker" / "docker-compose.yml")
    os.makedirs(os.path.dirname(compose_path), exist_ok=True)
    open(compose_path, "w", encoding="utf-8").close()
    # leaf=docker, service=pwn-stack, hash(relpath=vulhub/CVE-2026-33032/docker)
    assert _resolve_compose_service_image(compose_path, "pwn-stack", {}) == (
        "docker-pwn-stack-f66de18b"
    )


def test_compose_explicit_image_kept_and_services_differ(allowed_base):
    base_dir, _project_dir = allowed_base
    compose_path = str(base_dir / "labs" / "moesec" / "docker-compose.yml")
    os.makedirs(os.path.dirname(compose_path), exist_ok=True)
    open(compose_path, "w", encoding="utf-8").close()

    assert _resolve_compose_service_image(
        compose_path, "web", {"image": "custom/web:1.0"}
    ) == "custom/web:1.0"
    web = _resolve_compose_service_image(compose_path, "web", {})
    db = _resolve_compose_service_image(compose_path, "db", {})
    # leaf=moesec, hash(relpath=labs/moesec)；同 leaf 不同 service 可区分，同名目录靠 hash 防撞
    assert web == "moesec-web-4d81ff30"
    assert db == "moesec-db-4d81ff30"


def test_compose_default_image_dedupes_leaf_eq_service_and_hashes_differ(allowed_base):
    base_dir, _project_dir = allowed_base
    path_a = str(base_dir / "web-rce" / "web-ezphp" / "docker-compose.yml")
    path_b = str(base_dir / "other" / "web-ezphp" / "docker-compose.yml")
    for compose_path in (path_a, path_b):
        os.makedirs(os.path.dirname(compose_path), exist_ok=True)
        open(compose_path, "w", encoding="utf-8").close()

    a = _resolve_compose_service_image(path_a, "web-ezphp", {})
    b = _resolve_compose_service_image(path_b, "web-ezphp", {})
    hash_a = hashlib.sha1(b"web-rce/web-ezphp").hexdigest()[:8]
    hash_b = hashlib.sha1(b"other/web-ezphp").hexdigest()[:8]
    # leaf == service 时不重复拼接；同名末级目录靠 relpath hash 区分
    assert a == f"web-ezphp-{hash_a}"
    assert b == f"web-ezphp-{hash_b}"
    assert a != b


def test_shared_flag_warning_only_for_multi_service_missing_flag():
    """仅多容器且未下发 FLAG 时给出提示，供日志与 API compose_warnings 复用。"""
    from services.container.compose import _shared_flag_warning

    services = {
        "web": {"environment": ["FLAG=${FLAG}"]},
        "db": {"environment": ["FLAG=${FLAG}"]},
    }

    assert _shared_flag_warning(services, {}, multi_service=True)
    assert _shared_flag_warning(services, {"FLAG": "   "}, multi_service=True)
    assert _shared_flag_warning(services, {"FLAG": "flag{x}"}, multi_service=True) is None
    assert _shared_flag_warning(services, {}, multi_service=False) is None
    # 没有任何 service 引用 ${FLAG} 时不提示（题目本来就不需要 flag）
    assert _shared_flag_warning({"db": {"environment": {"A": "1"}}}, {}, multi_service=True) is None


def test_collect_unsupported_compose_fields_ignores_implemented_fields():
    warnings = collect_unsupported_compose_fields(
        {
            "web": {
                "image": "nginx",
                "volumes": ["./data:/data"],
                "privileged": True,
                "depends_on": ["db"],
            }
        }
    )
    assert warnings == []


def test_collect_unsupported_compose_fields_flags_host_network():
    warnings = collect_unsupported_compose_fields(
        {"web": {"image": "nginx", "network_mode": "host"}}
    )
    assert len(warnings) == 1
    assert "network_mode" in warnings[0]


def test_prepare_compose_services_policy_error_on_unsupported(monkeypatch):
    monkeypatch.setattr(config, "COMPOSE_UNSUPPORTED", "error")
    monkeypatch.setattr(config, "COMPOSE_POLICY", "ctf")
    warnings, error = prepare_compose_services_policy(
        {"web": {"image": "nginx", "network_mode": "host"}}
    )
    assert warnings
    assert error is not None
    assert "network_mode" in error


def test_prepare_compose_services_policy_warns_by_default(monkeypatch):
    monkeypatch.setattr(config, "COMPOSE_UNSUPPORTED", "warn")
    monkeypatch.setattr(config, "COMPOSE_POLICY", "ctf")
    warnings, error = prepare_compose_services_policy(
        {"web": {"image": "nginx", "healthcheck": {"test": ["CMD", "true"]}}}
    )
    assert warnings
    assert error is None


def test_order_compose_services_respects_depends_on():
    services = {
        "web": {"image": "nginx", "depends_on": ["db"]},
        "db": {"image": "mysql:8"},
    }
    ordered = order_compose_services(services)
    assert [name for name, _service in ordered] == ["db", "web"]


def test_order_compose_services_rejects_cycle():
    services = {
        "a": {"depends_on": ["b"]},
        "b": {"depends_on": ["a"]},
    }
    with pytest.raises(ValueError, match="循环依赖"):
        order_compose_services(services)


def test_resolve_compose_service_volumes_bind_mount(allowed_base):
    _base_dir, project_dir = allowed_base
    compose_path = str(project_dir / "docker-compose.yml")
    service = {"volumes": ["./data:/mnt/data:ro"]}

    resolved = resolve_compose_service_volumes(compose_path, "web", service)

    host_path = os.path.realpath(str(project_dir / "data"))
    assert host_path in resolved
    assert resolved[host_path]["bind"] == "/mnt/data"
    assert resolved[host_path]["mode"] == "ro"


def test_resolve_compose_service_volumes_rejects_named_volume(allowed_base):
    _base_dir, project_dir = allowed_base
    compose_path = str(project_dir / "docker-compose.yml")
    service = {"volumes": ["mydata:/var/lib/mysql"]}

    with pytest.raises(ValidationError, match="named volume"):
        resolve_compose_service_volumes(compose_path, "db", service)


def test_resolve_compose_service_volumes_rejects_docker_sock(allowed_base):
    _base_dir, project_dir = allowed_base
    compose_path = str(project_dir / "docker-compose.yml")
    service = {"volumes": ["/var/run/docker.sock:/var/run/docker.sock"]}

    with pytest.raises(ValidationError, match="Docker Socket|禁止挂载"):
        resolve_compose_service_volumes(compose_path, "evil", service)


def test_build_container_create_kwargs_maps_privileged_and_caps():
    kwargs = build_container_create_kwargs(
        image="abc",
        name="test",
        ports={},
        privileged=True,
        cap_add=["NET_ADMIN"],
        cap_drop=["ALL"],
        volumes={"/host": {"bind": "/container", "mode": "rw"}},
    )
    assert kwargs["privileged"] is True
    assert kwargs["cap_add"] == ["NET_ADMIN"]
    assert kwargs["cap_drop"] == ["ALL"]
    assert kwargs["volumes"] == {"/host": {"bind": "/container", "mode": "rw"}}
