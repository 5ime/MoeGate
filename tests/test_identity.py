"""节点身份与归属隔离的回归用例。

守的是一条底线：**谁能碰哪台靶机，必须由服务端验过的身份决定**，
而不是调用方在 header 里自称的字符串。
"""
import hashlib
import hmac
import time
from unittest.mock import MagicMock

import pytest

from config import config
from middleware import identity as id_mod

SECRET = "node-secret-ForRegression-9f3a2b7c5d1e8a04"


def _sign(user: str, realm: str = "default", ts: int = None, secret: str = SECRET) -> dict:
    return id_mod.signing_headers(secret, user, realm, ts)


@pytest.fixture
def node_mode(monkeypatch):
    monkeypatch.setattr(config, "MOEGATE_NODE_SECRET", SECRET)
    monkeypatch.setattr(config, "MOEGATE_REQUIRE_IDENTITY", True)
    monkeypatch.setattr(config, "MOEGATE_ENFORCE_OWNERSHIP", True)
    return config


@pytest.fixture
def client():
    from app import app

    return app.test_client()


def _api_key():
    return config.API_KEY


def _headers(user: str, **kwargs):
    headers = {"X-API-Key": _api_key(), "Content-Type": "application/json"}
    headers.update(_sign(user, **kwargs))
    return headers


def test_off_by_default_keeps_single_key_behaviour(monkeypatch):
    monkeypatch.setattr(config, "MOEGATE_NODE_SECRET", None)
    assert not id_mod.enabled()
    identity = id_mod.resolve_identity(MagicMock(), "api_key")
    assert identity is not None
    assert identity.scoped is False
    # 未启用时不按归属过滤
    assert id_mod.owner_allowed("someone-else/whatever") is True


def test_signed_headers_are_accepted(node_mode):
    from flask import Flask
    from flask import request as flask_request

    app = Flask(__name__)
    with app.test_request_context(headers=_sign("alice", realm="moectf")):
        identity = id_mod.resolve_identity(flask_request, "api_key")
        assert identity is not None
        assert identity.user == "alice"
        assert identity.realm == "moectf"
        assert identity.label_value == "moectf/alice"


def test_bad_signature_is_rejected(node_mode):
    from flask import Flask
    from flask import request as flask_request

    headers = _sign("alice")
    headers[id_mod.SIGN_HEADER] = "0" * 64
    app = Flask(__name__)
    with app.test_request_context(headers=headers):
        assert id_mod.resolve_identity(flask_request, "api_key") is None


def test_stale_timestamp_is_rejected(node_mode):
    from flask import Flask
    from flask import request as flask_request

    app = Flask(__name__)
    headers = _sign("alice", ts=int(time.time()) - id_mod.CLOCK_SKEW_SEC - 5)
    with app.test_request_context(headers=headers):
        assert id_mod.resolve_identity(flask_request, "api_key") is None


def test_illegal_user_charset_is_rejected(node_mode):
    from flask import Flask
    from flask import request as flask_request

    # 签名本身是对得上的，但用户名含非法字符（会被写进 label / 日志）
    header = _sign("alice")
    header[id_mod.USER_HEADER] = "alice/../root"
    moment = header[id_mod.TS_HEADER]
    header[id_mod.SIGN_HEADER] = hmac.new(
        SECRET.encode(), f"alice/../root\ndefault\n{moment}".encode(), hashlib.sha256
    ).hexdigest()
    app = Flask(__name__)
    with app.test_request_context(headers=header):
        assert id_mod.resolve_identity(flask_request, "api_key") is None


def test_node_mode_rejects_unsigned_request(client, node_mode):
    resp = client.get("/api/v1/containers", headers={"X-API-Key": _api_key()})
    assert resp.status_code == 401
    assert "身份" in resp.get_json()["msg"]


def test_node_mode_accepts_signed_request(client, node_mode):
    resp = client.get("/api/v1/containers", headers=_headers("alice"))
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert data["scoped"] is True


def test_ownership_label_written_from_verified_identity(client, node_mode, monkeypatch):
    """客户端自己写 X-User-Id 不会成为归属。"""
    captured = {}

    def fake_start(dto, app_config=None):
        captured.update(dto)
        return {"container_id": "c1"}

    monkeypatch.setattr("routes.containers.start_container", fake_start)

    resp = client.post(
        "/api/v1/containers",
        headers={**_headers("alice", realm="moectf"), "X-User-Id": "bob"},
        json={"image": "nginx:alpine"},
    )
    assert resp.status_code == 200
    assert captured["_meta"]["owner"] == "moectf/alice"
    # 展示字段也归到验签身份，避免"自称 bob"
    assert captured["_meta"]["created_by"] == "alice"


def test_identity_owns_label(node_mode):
    owner = id_mod.Identity(user="alice", realm="moectf")
    assert owner.owns("moectf/alice")
    assert not owner.owns("moectf/bob")
    assert not owner.owns(None)  # 无主容器不能被任意人接管
    assert not owner.owns("default/alice")  # realm 不匹配也不行


def test_list_filters_by_owner(monkeypatch, node_mode):
    from flask import Flask, g

    from services.container import info

    def container(cid, owner):
        item = MagicMock()
        item.id = cid
        item.name = cid
        item.status = "running"
        item.attrs = {
            "Config": {"Labels": {"moegate.managed": "true", "moegate.owner": owner}},
            "State": {"StartedAt": ""},
            "NetworkSettings": {"Ports": {}},
            "Created": "",
        }
        return item

    mine = container("c1", "moectf/alice")
    others = container("c2", "moectf/bob")
    legacy = container("c3", None)

    client = MagicMock()
    client.containers.list.return_value = [mine, others, legacy]
    monkeypatch.setattr(info, "ensure_client", lambda: client)

    app = Flask(__name__)
    with app.test_request_context():
        g.identity = id_mod.Identity(user="alice", realm="moectf")
        data = info.list_containers()

    assert [item["id"] for item in data["containers"]] == ["c1"]
    assert data["scoped"] is True


def test_operation_on_other_owners_container_is_hidden(monkeypatch, node_mode):
    from flask import Flask, g

    from services.container import operations

    other = MagicMock()
    other.id = "c2"
    other.attrs = {"Config": {"Labels": {"moegate.managed": "true", "moegate.owner": "moectf/bob"}}}

    manager = MagicMock()
    manager.get_container.return_value = None
    client = MagicMock()
    client.containers.get.return_value = other
    monkeypatch.setattr(operations, "get_container_manager", lambda: manager)
    monkeypatch.setattr(operations, "ensure_client", lambda: client)

    app = Flask(__name__)
    with app.test_request_context():
        g.identity = id_mod.Identity(user="alice", realm="moectf")
        assert operations._resolve_managed_container("c2") is None


def test_admin_scope_can_see_everything(monkeypatch, node_mode):
    monkeypatch.setattr(config, "MOEGATE_REQUIRE_IDENTITY", False)
    from flask import Flask
    from flask import request as flask_request

    app = Flask(__name__)
    with app.test_request_context():
        identity = id_mod.resolve_identity(flask_request, "api_key")
        assert identity.scoped is False
        assert id_mod.owner_allowed("someone/else")


def test_session_auth_is_always_admin(node_mode):
    """节点强制身份开启时，WebUI Cookie 会话仍应按管理员放行。"""
    from flask import Flask
    from flask import request as flask_request

    app = Flask(__name__)
    with app.test_request_context():
        identity = id_mod.resolve_identity(flask_request, "session")
        assert identity is not None
        assert identity.user == "admin"
        assert identity.source == "session"
        assert identity.scoped is False
        assert id_mod.owner_allowed("moectf/alice")


def test_node_mode_session_cookie_can_list_containers(client, node_mode):
    login = client.post(
        "/api/v1/auth/login",
        json={"api_key": _api_key()},
        headers={"Content-Type": "application/json"},
    )
    assert login.status_code == 200
    resp = client.get("/api/v1/containers")
    assert resp.status_code == 200
    assert resp.get_json()["data"]["scoped"] is False
