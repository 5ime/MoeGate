"""Compose 策略与创建元数据 labels 测试。"""

from services.container.compose_policy import validate_compose_policy
from utils.creation_meta import build_creation_meta_labels


class TestCreationMetaLabels:
    def test_builds_labels_from_meta(self):
        labels = build_creation_meta_labels({
            "created_by": "platform-admin",
            "request_id": "req-abc",
            "source_ip": "10.0.0.1",
        })
        assert labels["moegate.created_by"] == "platform-admin"
        assert labels["moegate.request_id"] == "req-abc"
        assert labels["moegate.source_ip"] == "10.0.0.1"

    def test_truncates_long_values(self):
        labels = build_creation_meta_labels({
            "created_by": "x" * 200,
            "request_id": "y" * 100,
        })
        assert len(labels["moegate.created_by"]) == 128
        assert len(labels["moegate.request_id"]) == 64

    def test_empty_meta_returns_empty(self):
        assert build_creation_meta_labels(None) == {}
        assert build_creation_meta_labels({}) == {}


class TestComposePolicy:
    def test_ctf_mode_allows_privileged(self, monkeypatch):
        monkeypatch.setattr("services.container.compose_policy.config.COMPOSE_POLICY", "ctf")
        services = {"web": {"privileged": True, "network_mode": "host"}}
        assert validate_compose_policy(services) is None

    def test_strict_rejects_privileged(self, monkeypatch):
        monkeypatch.setattr("services.container.compose_policy.config.COMPOSE_POLICY", "strict")
        services = {"web": {"privileged": True}}
        err = validate_compose_policy(services)
        assert err and "privileged" in err

    def test_strict_rejects_docker_sock_volume(self, monkeypatch):
        monkeypatch.setattr("services.container.compose_policy.config.COMPOSE_POLICY", "strict")
        services = {"web": {"volumes": ["/var/run/docker.sock:/var/run/docker.sock"]}}
        err = validate_compose_policy(services)
        assert err and "docker.sock" in err.lower()

    def test_strict_rejects_dangerous_cap(self, monkeypatch):
        monkeypatch.setattr("services.container.compose_policy.config.COMPOSE_POLICY", "strict")
        services = {"web": {"cap_add": ["SYS_ADMIN"]}}
        err = validate_compose_policy(services)
        assert err and "SYS_ADMIN" in err

    def test_strict_allows_safe_service(self, monkeypatch):
        monkeypatch.setattr("services.container.compose_policy.config.COMPOSE_POLICY", "strict")
        services = {
            "web": {
                "image": "nginx:latest",
                "ports": ["8080:80"],
            }
        }
        assert validate_compose_policy(services) is None


class TestCtfModeRiskWarnings:
    """ctf 模式放行高风险字段，但必须显式提示，不能静默生效。"""

    def test_ctf_warns_privileged_and_host_modes(self, monkeypatch):
        from services.container.compose_policy import prepare_compose_services_policy

        monkeypatch.setattr("services.container.compose_policy.config.COMPOSE_POLICY", "ctf")
        services = {
            "web": {
                "image": "nginx:latest",
                "privileged": True,
                "network_mode": "host",
                "cap_add": ["NET_ADMIN", "CHOWN"],
            }
        }
        warnings, policy_error = prepare_compose_services_policy(services)
        assert policy_error is None
        joined = " | ".join(warnings)
        assert "privileged=true" in joined
        assert "network_mode=host" in joined
        assert "NET_ADMIN" in joined and "CHOWN" not in joined

    def test_ctf_warns_host_ipc_pid(self, monkeypatch):
        from services.container.compose_policy import collect_risky_compose_fields

        monkeypatch.setattr("services.container.compose_policy.config.COMPOSE_POLICY", "ctf")
        warnings = collect_risky_compose_fields({"db": {"ipc": "host", "pid": "host"}})
        joined = " | ".join(warnings)
        assert "ipc=host" in joined and "pid=host" in joined

    def test_ctf_safe_service_has_no_risk_warning(self, monkeypatch):
        from services.container.compose_policy import prepare_compose_services_policy

        monkeypatch.setattr("services.container.compose_policy.config.COMPOSE_POLICY", "ctf")
        warnings, policy_error = prepare_compose_services_policy(
            {"web": {"image": "nginx:latest"}}
        )
        assert policy_error is None and warnings == []
