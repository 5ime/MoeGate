"""config/settings 环境解析与配置校验补充测试。"""
import os
from unittest.mock import patch

import pytest

from config.settings import (
    AppConfig,
    _get_bool_env,
    _get_csv_env,
    _get_float_env_optional,
    _get_int_env,
    _get_int_env_optional,
)

# 注意：生产模式会拒绝含 test/secret 等示例特征词的密钥，这里刻意避开
_TEST_API_KEY = "kX7mQ2vL9pR4wT8yB1nC5zF0dH3jS6gK"


def _valid_kwargs(base_dir: str, **overrides):
    kwargs = {
        "API_KEY": _TEST_API_KEY,
        "API_SESSION_SECRET": "Q5wE8rT2yU6iO9pA3sD7fG1hJ4kL0zX",
        "ALLOWED_BASE_DIR": base_dir,
        "MIN_PORT": 20000,
        "MAX_PORT": 30000,
        "MAX_CONTAINERS": 30,
        "ENABLE_API_SESSION_COOKIE": True,
        "DEBUG": True,
    }
    kwargs.update(overrides)
    return kwargs


@pytest.fixture
def base_dir(tmp_path):
    return str(tmp_path)


class TestEnvParsers:
    def test_get_int_env_uses_default_when_missing(self, monkeypatch):
        monkeypatch.delenv("TEST_INT_ENV", raising=False)
        assert _get_int_env("TEST_INT_ENV", 42) == 42

    def test_get_int_env_invalid_value_falls_back(self, monkeypatch):
        monkeypatch.setenv("TEST_INT_ENV", "not-a-number")
        with patch("config.settings.logger.warning") as mock_warning:
            assert _get_int_env("TEST_INT_ENV", 7) == 7
        mock_warning.assert_called_once()

    def test_get_int_env_optional_invalid_value(self, monkeypatch):
        monkeypatch.setenv("TEST_INT_OPT", "bad")
        with patch("config.settings.logger.warning"):
            assert _get_int_env_optional("TEST_INT_OPT", 9) == 9

    def test_get_int_env_optional_missing_returns_default(self, monkeypatch):
        monkeypatch.delenv("TEST_INT_OPT", raising=False)
        assert _get_int_env_optional("TEST_INT_OPT", None) is None

    def test_get_float_env_optional_invalid_value(self, monkeypatch):
        monkeypatch.setenv("TEST_FLOAT_OPT", "bad")
        with patch("config.settings.logger.warning"):
            assert _get_float_env_optional("TEST_FLOAT_OPT", 1.5) == 1.5

    def test_get_float_env_optional_missing(self, monkeypatch):
        monkeypatch.delenv("TEST_FLOAT_OPT", raising=False)
        assert _get_float_env_optional("TEST_FLOAT_OPT") is None

    def test_get_bool_env_truthy_values(self, monkeypatch):
        for value in ("true", "1", "yes", "on"):
            monkeypatch.setenv("TEST_BOOL", value)
            assert _get_bool_env("TEST_BOOL", False) is True

    def test_get_csv_env_splits_and_strips(self, monkeypatch):
        monkeypatch.setenv("TEST_CSV", " a , ,b, c ")
        assert _get_csv_env("TEST_CSV") == ["a", "b", "c"]

    def test_get_csv_env_empty_returns_list(self, monkeypatch):
        monkeypatch.delenv("TEST_CSV", raising=False)
        assert _get_csv_env("TEST_CSV") == []


class TestAppConfigValidation:
    def test_valid_config_initializes(self, base_dir):
        cfg = AppConfig(**_valid_kwargs(base_dir))
        assert cfg.API_KEY == _TEST_API_KEY
        assert os.path.isdir(cfg.ALLOWED_BASE_DIR)

    def test_resolves_relative_allowed_base_dir(self, tmp_path, monkeypatch):
        rel_name = "relative-allowed-base"
        rel_path = tmp_path / rel_name
        rel_path.mkdir()
        project_root = os.path.abspath(os.path.join(os.path.dirname(__import__("config.settings").__file__), ".."))
        monkeypatch.chdir(project_root)
        rel_for_config = os.path.relpath(str(rel_path), project_root)
        cfg = AppConfig(**_valid_kwargs(rel_for_config))
        assert cfg.ALLOWED_BASE_DIR == os.path.abspath(str(rel_path))

    @pytest.mark.parametrize(
        "overrides,match",
        [
            ({"MIN_PORT": 30000, "MAX_PORT": 20000}, "MIN_PORT"),
            ({"MIN_PORT": 1023}, "MIN_PORT"),
            ({"MAX_PORT": 70000}, "MAX_PORT"),
            ({"MAX_CONTAINERS": 0}, "MAX_CONTAINERS"),
            ({"MAX_CONTAINERS": 1001}, "MAX_CONTAINERS"),
            ({"MAX_TIME": 0}, "MAX_TIME"),
            ({"MAX_TIME": 86400 * 8}, "MAX_TIME"),
            ({"MAX_RENEW_TIMES": -1}, "MAX_RENEW_TIMES"),
            ({"WEBUI_POLL_INTERVAL_SEC": 0}, "WEBUI_POLL_INTERVAL_SEC"),
            ({"COMPOSE_MANAGED_SUBNET_POOL": "not-a-network"}, "COMPOSE_MANAGED_SUBNET_POOL"),
            ({"COMPOSE_MANAGED_SUBNET_POOL": "2001:db8::/32"}, "IPv4"),
            ({"COMPOSE_MANAGED_SUBNET_POOL": "172.30.0.0/16", "COMPOSE_MANAGED_SUBNET_PREFIX": 15}, "前缀长度"),
            ({"COMPOSE_MANAGED_SUBNET_PREFIX": 31}, "不能大于 30"),
            ({"MIN_PORT": 29990, "MAX_PORT": 30000, "MAX_CONTAINERS": 20}, "端口范围"),
            ({"API_KEY": ""}, "API_KEY"),
            ({"API_KEY": "your_secret_api_key"}, "API_KEY"),
            ({"API_SESSION_SECRET": "valid-api-key", "API_KEY": "valid-api-key"}, "API_SESSION_SECRET"),
            ({"ALLOWED_BASE_DIR": None}, "ALLOWED_BASE_DIR"),
            ({"CONTAINER_CPU_LIMIT": 0}, "CONTAINER_CPU_LIMIT"),
            ({"CONTAINER_CPU_SHARES": -1}, "CONTAINER_CPU_SHARES"),
            ({"RATE_LIMIT_PER_MIN": 0}, "RATE_LIMIT_PER_MIN"),
            ({"REQUEST_TIMEOUT": 0}, "REQUEST_TIMEOUT"),
            ({"RATE_LIMIT_MAX_TRACKED_KEYS": 0}, "RATE_LIMIT_MAX_TRACKED_KEYS"),
            ({"RATE_LIMIT_GC_INTERVAL_SECONDS": 0}, "RATE_LIMIT_GC_INTERVAL_SECONDS"),
            ({"SSE_MAX_LOG_LINE_LENGTH": 0}, "SSE_MAX_LOG_LINE_LENGTH"),
            ({"SSE_MAX_LOG_EVENTS": 0}, "SSE_MAX_LOG_EVENTS"),
            ({"ALERT_WEBHOOK_TIMEOUT": 0}, "ALERT_WEBHOOK_TIMEOUT"),
            ({"EXPIRE_RECONCILE_INTERVAL_SEC": 0}, "EXPIRE_RECONCILE_INTERVAL_SEC"),
            ({"LOG_FORMAT": "xml"}, "LOG_FORMAT"),
            (
                {"DEBUG": False, "TRUST_PROXY_HEADERS": True, "TRUSTED_PROXY_IPS": []},
                "TRUSTED_PROXY_IPS",
            ),
            (
                {"DEBUG": False, "ENABLE_PUBLIC_METRICS": True, "METRICS_TOKEN": None},
                "METRICS_TOKEN",
            ),
            (
                {"DEBUG": False, "API_KEY": "short-production-key"},
                "32 字符",
            ),
            (
                {"DEBUG": False, "API_SESSION_SECRET": "short-production-secret"},
                "API_SESSION_SECRET",
            ),
            ({"TRUSTED_PROXY_IPS": ["not-an-ip"]}, "TRUSTED_PROXY_IPS"),
            ({"COMPOSE_POLICY": "permissive"}, "COMPOSE_POLICY"),
            ({"COMPOSE_UNSUPPORTED": "ignore"}, "COMPOSE_UNSUPPORTED"),
        ],
    )
    def test_rejects_invalid_values(self, base_dir, overrides, match):
        kwargs = _valid_kwargs(base_dir, **overrides)
        with pytest.raises(ValueError, match=match):
            AppConfig(**kwargs)

    def test_rejects_missing_allowed_base_dir(self, base_dir):
        missing = os.path.join(base_dir, "does-not-exist")
        with pytest.raises(ValueError, match="不存在"):
            AppConfig(**_valid_kwargs(missing))

    def test_frp_requires_server_addr(self, base_dir):
        with pytest.raises(ValueError, match="FRP_SERVER_ADDR"):
            AppConfig(**_valid_kwargs(base_dir, ENABLE_FRP=True, FRP_SERVER_ADDR=None))

    def test_frp_domain_requires_suffix(self, base_dir):
        with pytest.raises(ValueError, match="FRP_DOMAIN_SUFFIX"):
            AppConfig(
                **_valid_kwargs(
                    base_dir,
                    ENABLE_FRP=True,
                    FRP_SERVER_ADDR="frp.example.com",
                    FRP_USE_DOMAIN=True,
                    FRP_DOMAIN_SUFFIX=None,
                )
            )

    def test_normalizes_frp_domain_suffix(self, base_dir):
        cfg = AppConfig(
            **_valid_kwargs(
                base_dir,
                FRP_DOMAIN_SUFFIX=".Example.com",
            )
        )
        assert cfg.FRP_DOMAIN_SUFFIX == "Example.com"

    def test_clears_empty_frp_domain_suffix(self, base_dir):
        cfg = AppConfig(**_valid_kwargs(base_dir, FRP_DOMAIN_SUFFIX="   "))
        assert cfg.FRP_DOMAIN_SUFFIX is None

    def test_rejects_frp_domain_suffix_with_protocol(self, base_dir):
        with pytest.raises(ValueError, match="FRP_DOMAIN_SUFFIX"):
            AppConfig(**_valid_kwargs(base_dir, FRP_DOMAIN_SUFFIX="https://example.com"))

    def test_session_cookie_can_be_disabled(self, base_dir):
        cfg = AppConfig(
            **_valid_kwargs(
                base_dir,
                ENABLE_API_SESSION_COOKIE=False,
                API_SESSION_SECRET=None,
            )
        )
        assert cfg.ENABLE_API_SESSION_COOKIE is False

    def test_production_accepts_minimum_length_secrets(self, base_dir):
        cfg = AppConfig(
            **_valid_kwargs(
                base_dir,
                DEBUG=False,
                API_KEY="0123456789abcdef" * 2,
                API_SESSION_SECRET="fedcba9876543210" * 2,
            )
        )
        assert cfg.API_KEY == "0123456789abcdef" * 2

    def test_rejects_empty_csrf_cookie_name(self, base_dir):
        with pytest.raises(ValueError, match="API_CSRF_COOKIE_NAME"):
            AppConfig(**_valid_kwargs(base_dir, API_CSRF_COOKIE_NAME="  "))

    def test_rejects_empty_csrf_header_name(self, base_dir):
        with pytest.raises(ValueError, match="API_CSRF_HEADER_NAME"):
            AppConfig(**_valid_kwargs(base_dir, API_CSRF_HEADER_NAME=""))

    def test_runtime_store_persist_defaults_true(self, base_dir):
        cfg = AppConfig(**_valid_kwargs(base_dir))
        assert cfg.RUNTIME_STORE_PERSIST is True

    def test_production_warnings_skip_in_debug(self, base_dir):
        cfg = AppConfig(**_valid_kwargs(base_dir, DEBUG=True))
        with patch("config.settings.logger.warning") as mock_warning:
            cfg._log_production_warnings()
        mock_warning.assert_not_called()


def test_config_module_generates_credentials_for_placeholder_key(tmp_path):
    """占位 API_KEY 不再直接报错，而是生成随机凭证并落盘（首次启动体验）。"""
    import subprocess
    import sys
    from pathlib import Path

    repo_root = Path(__file__).resolve().parent.parent
    env = os.environ.copy()
    env.pop("API_KEY", None)
    env.pop("API_SESSION_SECRET", None)
    env["API_KEY"] = "your_secret_api_key"
    env["ALLOWED_BASE_DIR"] = str(tmp_path)
    env["PYTHONPATH"] = str(repo_root)

    script = "import config.settings as s; print(s.config.API_KEY)"
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    generated = result.stdout.strip().splitlines()[-1]
    assert generated and generated != "your_secret_api_key"
    assert (tmp_path / ".moegate" / "credentials.json").is_file()



class TestProductionSecretStrength:
    """只查长度挡不住照抄示例的密钥。"""

    def test_rejects_example_like_api_key(self, base_dir):
        with pytest.raises(ValueError, match="特征词"):
            AppConfig(
                **_valid_kwargs(
                    base_dir,
                    DEBUG=False,
                    API_KEY="test-secret-api-key-for-ci-minimum-32-chars",
                )
            )

    def test_rejects_low_entropy_secret(self, base_dir):
        with pytest.raises(ValueError, match="多样性"):
            AppConfig(**_valid_kwargs(base_dir, DEBUG=False, API_KEY="a" * 40))

    def test_accepts_random_secret(self, base_dir):
        cfg = AppConfig(
            **_valid_kwargs(
                base_dir,
                DEBUG=False,
                API_KEY="AXwNxbBSAN7I-JHku_a2H2bARBZHUxYDVpzDCp4YJzc",
                API_SESSION_SECRET="UWUvs9oKh1v5EP0x0HxKwIASqVCJYQVddCJeGUH2kEU",
            )
        )
        assert cfg.API_KEY.endswith("Jzc")

    def test_accepts_random_secret_containing_marker_substring(self, base_dir):
        """随机密钥恰好含 "ci" 这类子串时不能误判（首次启动曾因此偶发失败）。"""
        cfg = AppConfig(
            **_valid_kwargs(
                base_dir,
                DEBUG=False,
                API_KEY="piGoEaeobCY5ywrPiXqKo6aGrmO6f51wqEcCIMHio5M",
                API_SESSION_SECRET="51GrKuZqF_PWZ7go6HGoWUCvQN7ppzf_2J57r3D_--A",
            )
        )
        assert cfg.API_KEY.startswith("piGo")
