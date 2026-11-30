"""测试公共 fixture。

CI 上没有 `.env`，这里先补齐最小可运行环境，再导入 `config`；
使用 setdefault，不覆盖开发者本地已设置的变量。
"""
import os
import tempfile

_TEST_BASE_DIR = os.path.join(tempfile.gettempdir(), "moegate-pytest-base")
os.makedirs(_TEST_BASE_DIR, exist_ok=True)

os.environ.setdefault("API_KEY", "kX7mQ2vL9pR4wT8yB1nC5zF0dH3jS6gK9pL2v")
os.environ.setdefault("API_SESSION_SECRET", "Q5wE8rT2yU6iO9pA3sD7fG1hJ4kL0zX3cV6b")
os.environ.setdefault("ALLOWED_BASE_DIR", _TEST_BASE_DIR)
os.environ.setdefault("API_DEBUG", "false")

import pytest  # noqa: E402
from flask import Flask  # noqa: E402

import services.runtime_store as runtime_store  # noqa: E402
from config import config  # noqa: E402
from routes.auth import bp as auth_bp  # noqa: E402
from routes.system_alerts import bp as system_alerts_bp  # noqa: E402
from routes.system_settings import bp as system_settings_bp  # noqa: E402
from routes.system_status import bp as system_status_bp  # noqa: E402


@pytest.fixture(autouse=True)
def _disable_runtime_persist(monkeypatch):
    """避免单测把运行态配置写进真实 ALLOWED_BASE_DIR。

    同时快照/还原所有运行态字段：接口测试会通过 runtime_store.set 直接改全局
    config，只 patch 部分字段时其余值会泄漏到后续用例（曾导致抓包参数串台）。
    """
    monkeypatch.setattr(config, "RUNTIME_STORE_PERSIST", False)
    snapshot = {name: getattr(config, name, None) for name in runtime_store.RUNTIME_FIELDS}
    snapshot["API_ALLOWED_NETWORKS"] = config.API_ALLOWED_NETWORKS
    runtime_store._backend = None
    yield
    for name, value in snapshot.items():
        try:
            setattr(config, name, value)
        except Exception:  # 只读属性不该出现，但别让清理掩盖真实失败
            pass
    runtime_store._backend = None


def create_system_test_client():
    app = Flask(__name__)
    app.register_blueprint(system_status_bp)
    app.register_blueprint(system_settings_bp)
    app.register_blueprint(system_alerts_bp)
    return app.test_client()


def create_auth_test_client():
    """注册 auth 与受保护 API 路由，用于 Session / CSRF 集成测试。"""
    app = Flask(__name__)
    app.register_blueprint(auth_bp)
    app.register_blueprint(system_status_bp)
    app.register_blueprint(system_alerts_bp)
    return app.test_client()
