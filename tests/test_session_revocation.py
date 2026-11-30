"""Session Cookie 吊销单测（logout 必须让 token 真的失效）。"""
import pytest

from config import config
from middleware import session as session_module
from middleware.session import (
    create_session_token,
    revoke_all_sessions,
    revoke_session_token,
    revoked_session_count,
    verify_session_token,
)


@pytest.fixture(autouse=True)
def _session_secret(monkeypatch):
    monkeypatch.setattr(config, "API_SESSION_SECRET", "unit-test-session-secret-key-1234567890")
    monkeypatch.setattr(config, "API_SESSION_TTL_SEC", 3600)
    revoke_all_sessions()
    yield
    revoke_all_sessions()


def test_fresh_token_is_valid():
    assert verify_session_token(create_session_token()) is True


def test_revoked_token_is_rejected():
    token = create_session_token()
    assert revoke_session_token(token) is True
    assert verify_session_token(token) is False
    assert revoked_session_count() >= 1


def test_revoke_is_per_session():
    victim = create_session_token()
    other = create_session_token()
    revoke_session_token(victim)
    assert verify_session_token(victim) is False
    assert verify_session_token(other) is True


def test_revoke_all_invalidates_every_existing_session():
    old_tokens = [create_session_token() for _ in range(3)]
    revoke_all_sessions()
    assert all(verify_session_token(token) is False for token in old_tokens)
    # 吊销之后新签发的会话仍然可用
    assert verify_session_token(create_session_token()) is True


def test_revoke_invalid_token_returns_false():
    assert revoke_session_token("") is False
    assert revoke_session_token("garbage-token") is False


def test_tampered_token_is_rejected():
    token = create_session_token()
    assert verify_session_token(token[:-3] + "abc") is False


def test_old_version_token_is_rejected():
    """v1 无状态 token 不可吊销，升级后一律失效。"""
    payload = session_module._serializer().dumps({"v": 1})
    assert verify_session_token(payload) is False
