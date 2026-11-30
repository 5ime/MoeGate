"""app.py 工厂、路由与错误处理补充测试。"""
import os
import tempfile
from unittest.mock import MagicMock, patch

import pytest
from flask import abort

from app import (
    _ALLOWED_STATIC_EXT,
    create_app,
    resolve_web_static_dir,
    should_start_background_workers,
)
from config import config
from core.exceptions import ContainerServiceError


@pytest.fixture
def silence_background_workers(monkeypatch):
    mock_manager = MagicMock()
    monkeypatch.setattr("utils.container_manager.get_container_manager", lambda: mock_manager)
    return mock_manager


def _make_app(monkeypatch, silence_background_workers, **config_overrides):
    monkeypatch.setattr("services.runtime_store.reset_session", lambda: None)
    for key, value in config_overrides.items():
        monkeypatch.setattr(config, key, value)
    app = create_app()
    app.config["TESTING"] = True
    return app


class TestShouldStartBackgroundWorkers:
    def test_starts_when_not_debug(self, monkeypatch):
        monkeypatch.setattr(config, "DEBUG", False)
        assert should_start_background_workers() is True

    def test_starts_in_werkzeug_reloader_child(self, monkeypatch):
        monkeypatch.setattr(config, "DEBUG", True)
        monkeypatch.setenv("WERKZEUG_RUN_MAIN", "true")
        assert should_start_background_workers() is True

    def test_skips_in_werkzeug_reloader_parent(self, monkeypatch):
        monkeypatch.setattr(config, "DEBUG", True)
        monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)
        assert should_start_background_workers() is False


class TestResolveWebStaticDir:
    def test_uses_static_dir_when_index_exists(self, monkeypatch):
        with tempfile.TemporaryDirectory() as root:
            static_dir = os.path.join(root, "static")
            os.makedirs(static_dir)
            with open(os.path.join(static_dir, "index.html"), "w", encoding="utf-8") as handle:
                handle.write("<html></html>")
            monkeypatch.setattr("app.os.path.dirname", lambda _path: root)
            assert resolve_web_static_dir() == static_dir

    def test_returns_static_dir_when_missing_index(self, monkeypatch):
        with tempfile.TemporaryDirectory() as root:
            static_dir = os.path.join(root, "static")
            os.makedirs(static_dir, exist_ok=True)
            monkeypatch.setattr("app.os.path.dirname", lambda _path: root)
            assert resolve_web_static_dir() == static_dir


class TestCreateApp:
    def test_disables_webui_when_configured(self, monkeypatch, silence_background_workers):
        app = _make_app(monkeypatch, silence_background_workers, ENABLE_WEBUI=False)
        with app.test_client() as client:
            response = client.get("/")
        assert response.status_code == 404

    def test_skips_workers_in_debug_reloader_parent(self, monkeypatch):
        monkeypatch.setattr(config, "DEBUG", True)
        monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)
        mock_manager = MagicMock()
        with patch("utils.container_manager.get_container_manager", return_value=mock_manager):
            create_app()
        mock_manager.reconcile_managed_containers.assert_not_called()
        mock_manager.start_reconcile_worker.assert_not_called()

    def test_registers_frp_event_handler_when_enabled(self, monkeypatch, silence_background_workers):
        from services.frp.event_handler import handle_container_created

        mock_bus = MagicMock()
        monkeypatch.setattr("core.events.get_event_bus", lambda: mock_bus)
        _make_app(monkeypatch, silence_background_workers, ENABLE_FRP=True)
        mock_bus.subscribe.assert_called_with("container.created", handle_container_created)

    def test_enables_cors_for_debug_without_explicit_origins(self, monkeypatch, silence_background_workers):
        with patch("app.CORS") as mock_cors:
            _make_app(
                monkeypatch,
                silence_background_workers,
                DEBUG=True,
                CORS_ALLOWED_ORIGINS=[],
            )
        mock_cors.assert_called_once()
        origins = mock_cors.call_args[1]["resources"][r"/api/v1/*"]["origins"]
        assert "http://localhost:5173" in origins

    def test_warns_when_production_has_no_cors(self, monkeypatch, silence_background_workers):
        with patch("app.logger.warning") as mock_warning:
            _make_app(
                monkeypatch,
                silence_background_workers,
                DEBUG=False,
                CORS_ALLOWED_ORIGINS=[],
            )
        assert any("CORS_ALLOWED_ORIGINS" in str(call.args[0]) for call in mock_warning.call_args_list)

    def test_registers_cors_with_explicit_origins(self, monkeypatch, silence_background_workers):
        with patch("app.CORS") as mock_cors:
            _make_app(
                monkeypatch,
                silence_background_workers,
                DEBUG=False,
                CORS_ALLOWED_ORIGINS=["https://panel.example.com"],
            )
        origins = mock_cors.call_args[1]["resources"][r"/api/v1/*"]["origins"]
        assert origins == ["https://panel.example.com"]


class TestHealthAndMetrics:
    def test_healthz_returns_200_when_docker_pings(self, monkeypatch, silence_background_workers):
        client = MagicMock()
        client.ping.return_value = True
        monkeypatch.setattr("infra.docker.ensure_client", lambda: client)
        app = _make_app(monkeypatch, silence_background_workers)
        with app.test_client() as test_client:
            response = test_client.get("/healthz")
        assert response.status_code == 200

    def test_healthz_returns_503_when_docker_unavailable(self, monkeypatch, silence_background_workers):
        monkeypatch.setattr("infra.docker.ensure_client", lambda: None)
        app = _make_app(monkeypatch, silence_background_workers)
        with app.test_client() as test_client:
            response = test_client.get("/healthz")
        assert response.status_code == 503

    def test_healthz_returns_503_when_ping_fails(self, monkeypatch, silence_background_workers):
        client = MagicMock()
        client.ping.side_effect = RuntimeError("docker down")
        monkeypatch.setattr("infra.docker.ensure_client", lambda: client)
        app = _make_app(monkeypatch, silence_background_workers)
        with app.test_client() as test_client:
            response = test_client.get("/healthz")
        assert response.status_code == 503

    def test_metrics_route_rejects_missing_token(self, monkeypatch, silence_background_workers):
        app = _make_app(
            monkeypatch,
            silence_background_workers,
            ENABLE_PUBLIC_METRICS=False,
            METRICS_TOKEN="metrics-secret",
        )
        with app.test_client() as client:
            response = client.get("/metrics")
        assert response.status_code == 401

    def test_metrics_route_requires_token_when_public_without_secret(self, monkeypatch, silence_background_workers):
        app = _make_app(
            monkeypatch,
            silence_background_workers,
            ENABLE_PUBLIC_METRICS=True,
            METRICS_TOKEN=None,
        )
        with app.test_client() as client:
            response = client.get("/metrics")
        assert response.status_code == 401

    def test_metrics_route_renders_with_token(self, monkeypatch, silence_background_workers):
        monkeypatch.setattr("core.metrics.render_prometheus_metrics", lambda: ("metrics", 200, {"Content-Type": "text/plain"}))
        app = _make_app(
            monkeypatch,
            silence_background_workers,
            ENABLE_PUBLIC_METRICS=True,
            METRICS_TOKEN="metrics-secret",
        )
        with app.test_client() as client:
            response = client.get("/metrics", headers={"X-Metrics-Token": "metrics-secret"})
        assert response.status_code == 200


class TestStaticRoutes:
    def test_serves_index_and_static_assets(self, monkeypatch, silence_background_workers):
        with tempfile.TemporaryDirectory() as static_dir:
            with open(os.path.join(static_dir, "index.html"), "w", encoding="utf-8") as handle:
                handle.write("<html>ok</html>")
            assets = os.path.join(static_dir, "assets")
            os.makedirs(assets)
            with open(os.path.join(assets, "app.js"), "w", encoding="utf-8") as handle:
                handle.write("console.log('ok')")

            monkeypatch.setattr("app.resolve_web_static_dir", lambda: static_dir)
            app = _make_app(monkeypatch, silence_background_workers, ENABLE_WEBUI=True)

            with app.test_client() as client:
                assert client.get("/").status_code == 200
                assert client.get("/static/assets/app.js").status_code == 200
                assert client.get("/dashboard").status_code == 200

    def test_static_route_rejects_api_prefix(self, monkeypatch, silence_background_workers):
        with tempfile.TemporaryDirectory() as static_dir:
            with open(os.path.join(static_dir, "index.html"), "w", encoding="utf-8") as handle:
                handle.write("<html></html>")
            monkeypatch.setattr("app.resolve_web_static_dir", lambda: static_dir)
            app = _make_app(monkeypatch, silence_background_workers, ENABLE_WEBUI=True)
            with app.test_client() as client:
                response = client.get("/api/v1/not-from-static")
            assert response.status_code == 404

    def test_static_route_rejects_illegal_path(self, monkeypatch, silence_background_workers):
        with tempfile.TemporaryDirectory() as static_dir:
            with open(os.path.join(static_dir, "index.html"), "w", encoding="utf-8") as handle:
                handle.write("<html></html>")
            monkeypatch.setattr("app.resolve_web_static_dir", lambda: static_dir)
            app = _make_app(monkeypatch, silence_background_workers, ENABLE_WEBUI=True)
            with app.test_request_context("/"):
                response = app.view_functions["serve_static"]("static/../index.html")
            assert response[1] == 400

    def test_static_route_serves_allowed_file_via_catch_all(self, tmp_path, monkeypatch, silence_background_workers):
        static_dir = str(tmp_path)
        (tmp_path / "index.html").write_text("<html></html>", encoding="utf-8")
        (tmp_path / "app.js").write_text("console.log('ok')", encoding="utf-8")
        monkeypatch.setattr("app.resolve_web_static_dir", lambda: static_dir)
        app = _make_app(monkeypatch, silence_background_workers, ENABLE_WEBUI=True)
        with app.test_request_context("/"):
            response = app.view_functions["serve_static"]("static/app.js")
        assert response.status_code == 200

    def test_static_route_rejects_disallowed_extension(self, monkeypatch, silence_background_workers):
        with tempfile.TemporaryDirectory() as static_dir:
            with open(os.path.join(static_dir, "index.html"), "w", encoding="utf-8") as handle:
                handle.write("<html></html>")
            monkeypatch.setattr("app.resolve_web_static_dir", lambda: static_dir)
            app = _make_app(monkeypatch, silence_background_workers, ENABLE_WEBUI=True)
            ext = ".bin"
            assert ext not in _ALLOWED_STATIC_EXT
            with app.test_request_context("/"):
                response = app.view_functions["serve_static"]("static/secret.bin")
            assert response[1] == 404

    def test_static_route_rejects_api_prefix_in_catch_all(self, monkeypatch, silence_background_workers):
        with tempfile.TemporaryDirectory() as static_dir:
            with open(os.path.join(static_dir, "index.html"), "w", encoding="utf-8") as handle:
                handle.write("<html></html>")
            monkeypatch.setattr("app.resolve_web_static_dir", lambda: static_dir)
            app = _make_app(monkeypatch, silence_background_workers, ENABLE_WEBUI=True)
            with app.test_request_context("/"):
                response = app.view_functions["serve_static"]("api/v1/unknown")
            assert response[1] == 404


class TestRequestHooksAndErrors:
    def test_request_id_from_header_and_security_headers(self, monkeypatch, silence_background_workers):
        app = _make_app(monkeypatch, silence_background_workers, DEBUG=True)
        with app.test_client() as client:
            response = client.get("/healthz", headers={"X-Request-Id": "trace-abc"})
        assert response.headers.get("X-Request-Id") == "trace-abc"
        assert response.headers.get("X-Content-Type-Options") == "nosniff"
        assert "Content-Security-Policy" not in response.headers

    def test_error_handlers(self, monkeypatch, silence_background_workers):
        app = _make_app(monkeypatch, silence_background_workers)

        @app.route("/_test/container-error")
        def _container_error():
            raise ContainerServiceError("容器错误", 418)

        @app.route("/_test/runtime-error")
        def _runtime_error():
            raise RuntimeError("boom")

        @app.route("/_test/internal", methods=["GET"])
        def _internal():
            abort(500)

        @app.route("/_test/bad-request", methods=["POST"])
        def _bad_request():
            abort(400)

        @app.route("/_test/too-large", methods=["POST"])
        def _too_large():
            abort(413)

        @app.route("/_test/unavailable", methods=["GET"])
        def _unavailable():
            abort(503)

        @app.route("/_test/rate-limited", methods=["GET"])
        def _rate_limited():
            abort(429)

        @app.route("/api/v1/_test/unauthorized", methods=["GET"])
        def _unauthorized():
            abort(401)

        with app.test_client() as client:
            missing = client.get("/api/v1/definitely-missing-route")
            assert missing.status_code == 404
            assert missing.get_json()["code"] == 404

            unauthorized = client.get("/api/v1/_test/unauthorized")
            assert unauthorized.status_code == 401
            assert unauthorized.get_json()["msg"] == "未授权"

            assert client.post("/healthz").status_code == 405
            assert client.get("/_test/container-error").status_code == 418
            assert client.get("/_test/runtime-error").status_code == 500
            assert client.get("/_test/internal").status_code == 500
            assert client.post("/_test/bad-request").status_code == 400
            assert client.get("/_test/unavailable").status_code == 503
            assert client.post("/_test/too-large").status_code == 413
            assert client.get("/_test/rate-limited").status_code == 429

    def test_webui_basic_auth_hook_blocks_index(self, monkeypatch, silence_background_workers):
        with tempfile.TemporaryDirectory() as static_dir:
            with open(os.path.join(static_dir, "index.html"), "w", encoding="utf-8") as handle:
                handle.write("<html></html>")
            monkeypatch.setattr("app.resolve_web_static_dir", lambda: static_dir)
            monkeypatch.setattr(config, "WEBUI_BASIC_AUTH_USER", "admin")
            monkeypatch.setattr(config, "WEBUI_BASIC_AUTH_PASSWORD", "secret")
            app = _make_app(monkeypatch, silence_background_workers, ENABLE_WEBUI=True)
            with app.test_client() as client:
                response = client.get("/")
            assert response.status_code == 401


def test_parse_worker_args_variants():
    from app import _parse_worker_args

    assert _parse_worker_args(["gunicorn", "-w", "4", "app:app"]) == 4
    assert _parse_worker_args(["gunicorn", "--workers", "3"]) == 3
    assert _parse_worker_args(["gunicorn", "--workers=2"]) == 2
    assert _parse_worker_args(["gunicorn", "-w", "x"]) == 0
    assert _parse_worker_args(["-w"]) == 0


def test_detect_worker_count_from_env(monkeypatch):
    from app import _detect_worker_count

    monkeypatch.setenv("WEB_CONCURRENCY", "4")
    monkeypatch.delenv("GUNICORN_CMD_ARGS", raising=False)
    assert _detect_worker_count() >= 4


def test_detect_worker_count_defaults_to_one(monkeypatch):
    from app import _detect_worker_count

    monkeypatch.delenv("WEB_CONCURRENCY", raising=False)
    monkeypatch.delenv("GUNICORN_CMD_ARGS", raising=False)
    monkeypatch.setattr("os.getppid", lambda: 1)
    # 非 posix 直接返回 1；posix 下读 /proc/1/cmdline 也不会命中 worker 参数
    assert _detect_worker_count() == 1


def test_parse_worker_args_variants():
    from app import _parse_worker_args

    assert _parse_worker_args(["gunicorn", "-w", "4", "app:app"]) == 4
    assert _parse_worker_args(["gunicorn", "--workers", "3"]) == 3
    assert _parse_worker_args(["gunicorn", "--workers=2"]) == 2
    assert _parse_worker_args(["gunicorn", "-w", "x"]) == 0
    assert _parse_worker_args(["-w"]) == 0


def test_detect_worker_count_from_env(monkeypatch):
    from app import _detect_worker_count

    monkeypatch.setenv("WEB_CONCURRENCY", "4")
    monkeypatch.delenv("GUNICORN_CMD_ARGS", raising=False)
    assert _detect_worker_count() >= 4


def test_detect_worker_count_defaults_to_one(monkeypatch):
    from app import _detect_worker_count

    monkeypatch.delenv("WEB_CONCURRENCY", raising=False)
    monkeypatch.delenv("GUNICORN_CMD_ARGS", raising=False)
    monkeypatch.setattr("os.getppid", lambda: 1)
    # 非 posix 直接返回 1；posix 下读 /proc/1/cmdline 也不会命中 worker 参数
    assert _detect_worker_count() == 1
