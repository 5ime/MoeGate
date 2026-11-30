"""日志栈回归测试：尺寸解析、控制字符清洗、访问日志与证据读取审计。"""
import json
import logging
from logging import LogRecord

from config import config
from core.logging import (
    JsonLogFormatter,
    SanitizeLogFilter,
    parse_log_max_size,
)


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


def _capture_logger(name):
    handler = _Capture()
    logger = logging.getLogger(name)
    logger.addHandler(handler)
    return logger, handler


def test_parse_log_max_size_accepts_common_units():
    assert parse_log_max_size("10MB") == (10 * 1024 ** 2, True)
    assert parse_log_max_size("10mb") == (10 * 1024 ** 2, True)
    assert parse_log_max_size("512KB") == (512 * 1024, True)
    assert parse_log_max_size("1GB") == (1024 ** 3, True)
    # 旧实现把 "10M" / "10 MB" / "100" 解析成字节数（10/10/100），会瞬间写满或直接不轮转
    assert parse_log_max_size("10M") == (10 * 1024 ** 2, True)
    assert parse_log_max_size("10 MB") == (10 * 1024 ** 2, True)
    assert parse_log_max_size("100") == (100, True)


def test_parse_log_max_size_rejects_garbage_loudly():
    default = 10 * 1024 * 1024
    for value in ("abc", "0MB", "", "10MBjunk", ".5GB"):
        size, valid = parse_log_max_size(value)
        assert valid is False
        assert size == default


def test_sanitize_filter_prevents_log_forging():
    record = LogRecord(
        name="x",
        level=logging.INFO,
        pathname="f",
        lineno=1,
        msg="before\n2026-01-01 00:00:00 | INFO | forged",
        args=(),
        exc_info=None,
    )

    SanitizeLogFilter().filter(record)

    message = record.getMessage()
    assert "\n" not in message
    assert "\\n" in message
    assert message.startswith("before")


def test_sanitize_filter_escapes_crlf_and_tabs():
    record = LogRecord("x", logging.INFO, "f", 1, "a\r\nb\tc", (), None)
    SanitizeLogFilter().filter(record)
    assert record.getMessage() == "a\\nb\\tc"


def test_json_formatter_includes_request_context():
    record = LogRecord("x", logging.INFO, "f", 1, "hello", (), None)
    record.request_id = "req-1"
    record.client_ip = "10.0.0.1"

    payload = json.loads(JsonLogFormatter().format(record))

    assert payload["request_id"] == "req-1"
    assert payload["client_ip"] == "10.0.0.1"
    assert payload["message"] == "hello"
    assert payload["level"] == "INFO"


def test_access_log_records_method_path_status_and_request_id(monkeypatch):
    from app import create_app

    app = create_app()
    client = app.test_client()
    logger, handler = _capture_logger("moegate.access")
    try:
        response = client.get(
            "/api/v1/status",
            headers={"X-API-Key": config.API_KEY, "X-Request-Id": "audit-rid"},
        )
    finally:
        logger.removeHandler(handler)

    assert response.status_code == 200
    messages = [record.getMessage() for record in handler.records]
    assert any("API access" in text for text in messages)
    assert any("path=/api/v1/status" in text for text in messages)
    assert any("request_id=audit-rid" in text for text in messages)
    assert any("status=200" in text for text in messages)


def test_healthz_is_not_audited_as_access(monkeypatch):
    from app import create_app

    app = create_app()
    client = app.test_client()
    logger, handler = _capture_logger("moegate.access")
    try:
        client.get("/healthz")
    finally:
        logger.removeHandler(handler)

    assert handler.records == []


def test_evidence_download_is_audited_but_plain_read_is_not(monkeypatch):
    import routes.containers as container_routes
    from app import create_app

    monkeypatch.setattr(container_routes, "get_container_logs", lambda *a, **k: {"lines": []})
    app = create_app()
    client = app.test_client()
    logger, handler = _capture_logger("moegate.audit")
    try:
        client.get(
            "/api/v1/containers/abc/logs",
            headers={"X-API-Key": config.API_KEY, "X-Request-Id": "evt-1"},
        )
        plain = client.get("/api/v1/status", headers={"X-API-Key": config.API_KEY})
    finally:
        logger.removeHandler(handler)

    assert plain.status_code == 200
    messages = [record.getMessage() for record in handler.records]
    assert len(messages) == 1
    assert "/api/v1/containers/abc/logs" in messages[0]
    assert "request_id=evt-1" in messages[0]
    assert "audit" in messages[0]


def test_audit_skips_ordinary_container_reads():
    import routes.containers as container_routes
    from app import create_app

    app = create_app()
    client = app.test_client()
    logger, handler = _capture_logger("moegate.audit")
    try:
        container_routes.get_container_logs  # noqa: B018 - 仅确认模块可导入
        client.get(
            "/api/v1/containers",
            headers={"X-API-Key": config.API_KEY},
        )
    finally:
        logger.removeHandler(handler)

    assert handler.records == []


def test_webhook_exception_does_not_leak_bot_token(monkeypatch, caplog):
    from utils import alerts

    token = "SUPERSECRETBOTTOKEN123456"
    url = f"https://open.feishu.cn/open-apis/bot/v2/hook/{token}"
    monkeypatch.setattr(alerts.config, "ALERT_WEBHOOK_URL", url)

    def boom(*args, **kwargs):
        raise RuntimeError(f"Max retries exceeded with url: /open-apis/bot/v2/hook/{token}")

    monkeypatch.setattr(alerts, "post_webhook_json", boom)

    with caplog.at_level(logging.WARNING, logger="utils.alerts"):
        assert alerts.send_alert_message("test", {"message": "x"}) is False

    joined = "\n".join(record.getMessage() for record in caplog.records)
    assert token not in joined
