"""routes/auth 与 Session / CSRF 认证链集成测试。"""
from unittest.mock import patch

import pytest

from config import config
from tests.conftest import create_auth_test_client

TEST_API_KEY = "unit-test-key"
TEST_SESSION_SECRET = "unit-test-session-secret"


@pytest.fixture
def auth_config(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", TEST_API_KEY)
    monkeypatch.setattr(config, "API_SESSION_SECRET", TEST_SESSION_SECRET)
    monkeypatch.setattr(config, "ENABLE_API_SESSION_COOKIE", True)
    monkeypatch.setattr(config, "ENABLE_API_CSRF", True)
    monkeypatch.setattr(config, "API_CSRF_COOKIE_NAME", "moegate_csrf")
    monkeypatch.setattr(config, "API_CSRF_HEADER_NAME", "X-CSRF-Token")
    monkeypatch.setattr(config, "API_SESSION_COOKIE_NAME", "moegate_session")


def _client():
    return create_auth_test_client()


def _login(client, api_key=TEST_API_KEY):
    return client.post("/api/v1/auth/login", json={"api_key": api_key})


def _cookie_value(client, name):
    cookie = client.get_cookie(name)
    return cookie.value if cookie else None


def _csrf_headers(client):
    token = _cookie_value(client, config.API_CSRF_COOKIE_NAME)
    if not token:
        return {}
    return {config.API_CSRF_HEADER_NAME: token}


def test_session_status_unauthenticated(auth_config):
    client = _client()
    response = client.get("/api/v1/auth/session")

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["authenticated"] is False
    assert data["mode"] == "cookie"


def test_login_success_sets_session_and_csrf_cookies(auth_config):
    client = _client()
    response = _login(client)

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["data"]["authenticated"] is True
    assert payload["data"]["csrf_token"]
    assert _cookie_value(client, config.API_SESSION_COOKIE_NAME)
    assert _cookie_value(client, config.API_CSRF_COOKIE_NAME)


def test_login_rejects_invalid_api_key(auth_config):
    client = _client()
    response = _login(client, api_key="wrong-key")

    assert response.status_code == 401
    assert _cookie_value(client, config.API_SESSION_COOKIE_NAME) is None


def test_login_rejects_empty_api_key(auth_config):
    client = _client()
    response = client.post("/api/v1/auth/login", json={"api_key": "  "})

    assert response.status_code == 400


def test_login_disabled_when_session_cookie_off(auth_config, monkeypatch):
    monkeypatch.setattr(config, "ENABLE_API_SESSION_COOKIE", False)
    client = _client()
    response = _login(client)

    assert response.status_code == 400


def test_session_status_authenticated_after_login(auth_config):
    client = _client()
    _login(client)

    response = client.get("/api/v1/auth/session")
    assert response.status_code == 200
    assert response.get_json()["data"]["authenticated"] is True


def test_logout_clears_session(auth_config):
    client = _client()
    _login(client)

    response = client.post("/api/v1/auth/logout", headers=_csrf_headers(client))
    assert response.status_code == 200
    assert response.get_json()["data"]["authenticated"] is False

    status = client.get("/api/v1/auth/session")
    assert status.get_json()["data"]["authenticated"] is False


def test_logout_requires_csrf_with_active_session(auth_config):
    client = _client()
    _login(client)

    response = client.post("/api/v1/auth/logout")
    assert response.status_code == 403


def test_session_mutating_request_requires_csrf(auth_config):
    client = _client()
    _login(client)

    with patch("routes.system_status.send_alert_message", return_value=True):
        denied = client.post("/api/v1/alerts/test")
        allowed = client.post("/api/v1/alerts/test", headers=_csrf_headers(client))

    assert denied.status_code == 403
    assert allowed.status_code == 200


def test_session_get_request_does_not_require_csrf(auth_config):
    client = _client()
    _login(client)

    with patch("routes.system_status.collect_runtime_snapshot", return_value={"system": {}, "docker": {}}):
        response = client.get("/api/v1/status")

    assert response.status_code == 200


def test_api_key_header_bypasses_csrf(auth_config):
    client = _client()

    with patch("routes.system_status.send_alert_message", return_value=True):
        response = client.post(
            "/api/v1/alerts/test",
            headers={"X-API-Key": TEST_API_KEY},
        )

    assert response.status_code == 200


def test_csrf_disabled_allows_session_mutate_without_header(auth_config, monkeypatch):
    monkeypatch.setattr(config, "ENABLE_API_CSRF", False)
    client = _client()
    _login(client)

    with patch("routes.system_status.send_alert_message", return_value=True):
        response = client.post("/api/v1/alerts/test")

    assert response.status_code == 200


def test_custom_csrf_cookie_and_header_names(auth_config, monkeypatch):
    monkeypatch.setattr(config, "API_CSRF_COOKIE_NAME", "custom_csrf")
    monkeypatch.setattr(config, "API_CSRF_HEADER_NAME", "X-Custom-CSRF")
    client = _client()
    _login(client)

    token = _cookie_value(client, "custom_csrf")
    assert token

    with patch("routes.system_status.send_alert_message", return_value=True):
        denied = client.post("/api/v1/alerts/test")
        allowed = client.post("/api/v1/alerts/test", headers={"X-Custom-CSRF": token})

    assert denied.status_code == 403
    assert allowed.status_code == 200


def test_mismatched_csrf_token_rejected(auth_config):
    client = _client()
    _login(client)

    with patch("routes.system_status.send_alert_message", return_value=True):
        response = client.post(
            "/api/v1/alerts/test",
            headers={config.API_CSRF_HEADER_NAME: "not-the-cookie-value"},
        )

    assert response.status_code == 403


def test_logout_makes_leaked_cookie_unusable(auth_config):
    """清 Cookie 之外还必须在服务端吊销，否则已泄露的 Cookie 仍能登录。"""
    client = _client()
    assert _login(client).status_code == 200
    token = _cookie_value(client, config.API_SESSION_COOKIE_NAME)
    assert token

    assert client.get("/api/v1/auth/session").get_json()["data"]["authenticated"] is True
    logout = client.post("/api/v1/auth/logout", headers=_csrf_headers(client))
    assert logout.status_code == 200

    # 模拟"拿到过这个 Cookie 的人"：把旧 Cookie 原样发回来
    client.set_cookie(config.API_SESSION_COOKIE_NAME, token)
    assert client.get("/api/v1/auth/session").get_json()["data"]["authenticated"] is False


def test_logout_all_revokes_every_session(auth_config):
    client = _client()
    assert _login(client).status_code == 200
    first_token = _cookie_value(client, config.API_SESSION_COOKIE_NAME)

    other = _client()
    assert _login(other).status_code == 200
    second_token = _cookie_value(other, config.API_SESSION_COOKIE_NAME)
    assert first_token != second_token

    response = client.post(
        "/api/v1/auth/logout-all", headers={"X-API-Key": TEST_API_KEY}
    )
    assert response.status_code == 200

    for stale_token in (first_token, second_token):
        probe = _client()
        probe.set_cookie(config.API_SESSION_COOKIE_NAME, stale_token)
        assert probe.get("/api/v1/auth/session").get_json()["data"]["authenticated"] is False
