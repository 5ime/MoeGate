"""Compose 兼容性补丁回归：${VAR:-default}、internal 网络、被忽略字段的显式提示。"""
import pytest

from core.exceptions import ValidationError
from services.container.compose_env import (
    apply_compose_service_env,
    collect_service_var_references,
    parse_var_expression,
    substitute_compose_vars,
)
from services.container.compose_policy import collect_risky_compose_fields
from services.container.network_pool import build_compose_network_kwargs


def test_parse_var_expression_variants():
    assert parse_var_expression("FLAG") == ("FLAG", "", False)
    assert parse_var_expression("FLAG:-flag{default}") == ("FLAG", "flag{default}", True)
    assert parse_var_expression("FLAG-fallback") == ("FLAG", "fallback", True)


def test_substitute_uses_default_when_missing():
    assert substitute_compose_vars("${FLAG1:-flag{default}}", {}) == "flag{default}"
    assert substitute_compose_vars("${FLAG1:-flag{default}}", {"FLAG1": "flag{real}"}) == "flag{real}"
    assert substitute_compose_vars("${FLAG1}", {"FLAG1": "flag{real}"}) == "flag{real}"
    # 无默认值且未提供时保留原样，交给调用方报错
    assert substitute_compose_vars("${FLAG1}", {}) == "${FLAG1}"


def test_apply_env_accepts_default_syntax():
    service = {"environment": {"FLAG1": "${FLAG1:-flag{default}}"}}
    apply_compose_service_env(service, None, multi_service=True, service_name="web")
    assert service["environment"]["FLAG1"] == "flag{default}"

    service = {"environment": {"FLAG1": "${FLAG1:-flag{default}}"}}
    apply_compose_service_env(service, {"FLAG1": "flag{real}"}, multi_service=True, service_name="web")
    assert service["environment"]["FLAG1"] == "flag{real}"


def test_apply_env_still_rejects_truly_missing_var():
    service = {"environment": {"FLAG1": "${FLAG1}"}}
    with pytest.raises(ValidationError):
        apply_compose_service_env(service, None, multi_service=True, service_name="web")


def test_collect_references_strips_default_expression():
    refs = collect_service_var_references(
        {"environment": {"A": "${FLAG1:-x}", "B": "${FLAG2}"}, "command": ["sh", "-c", "echo ${FLAG3:-y}"]}
    )
    assert refs == {"FLAG1", "FLAG2", "FLAG3"}


def test_shared_flag_with_default_is_not_regenerated():
    service = {"environment": {"FLAG": "${FLAG:-flag{shared}}"}}
    apply_compose_service_env(service, None, multi_service=True, service_name="web")
    assert service["environment"]["FLAG"] == "flag{shared}"


def test_shared_flag_without_default_still_generated():
    service = {"environment": {"FLAG": "${FLAG}"}}
    apply_compose_service_env(service, None, multi_service=True, service_name="web")
    value = service["environment"]["FLAG"]
    assert value.startswith("flag{") and value != "${FLAG}"


def test_risky_fields_warn_restart_and_host_port():
    warnings = collect_risky_compose_fields(
        {"web": {"restart": "unless-stopped", "ports": ["8082:80"]}}
    )
    joined = " ".join(warnings)
    assert "restart" in joined
    assert "宿主端口" in joined


def test_risky_fields_quiet_for_restart_no():
    warnings = collect_risky_compose_fields({"web": {"restart": "no", "ports": ["80"]}})
    joined = " ".join(warnings)
    assert "restart" not in joined
    assert "宿主端口" not in joined


def test_build_compose_network_kwargs_passes_internal():
    kwargs = build_compose_network_kwargs({"driver": "bridge", "internal": True}, "proj-1")
    assert kwargs["internal"] is True
    assert kwargs["labels"]["moegate.managed"] == "true"
    assert kwargs["labels"]["moegate.compose_project_id"] == "proj-1"

    plain = build_compose_network_kwargs({"driver": "bridge"}, "proj-2")
    assert "internal" not in plain
