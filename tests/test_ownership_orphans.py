"""孤儿靶机认领与归属覆盖。"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from core.exceptions import ValidationError
from middleware.identity import Identity
from services.container import orphans
from utils import ownership_store


@pytest.fixture
def ownership_tmpdir(tmp_path, monkeypatch):
    monkeypatch.setattr("config.config.ALLOWED_BASE_DIR", str(tmp_path))
    ownership_store._STORES.clear()
    return tmp_path


def test_resolve_owner_prefers_label(ownership_tmpdir):
    ownership_store.claim_owner("cid", "contest/alice")
    assert ownership_store.resolve_owner("cid", "contest/bob") == "contest/bob"
    assert ownership_store.resolve_owner("cid", "") == "contest/alice"


def test_claim_orphan_scoped_self(ownership_tmpdir, monkeypatch):
    container = MagicMock()
    container.id = "abc123"
    container.name = "uuid-1"
    container.attrs = {"Config": {"Labels": {"moegate.managed": "true"}}}

    client = MagicMock()
    client.containers.get.return_value = container
    monkeypatch.setattr(orphans, "ensure_client", lambda: client)
    monkeypatch.setattr(orphans.identity, "scope_active", lambda: True)
    monkeypatch.setattr(
        orphans.identity,
        "current",
        lambda: Identity(user="alice", realm="moectf", source="node", scoped=True),
    )

    result = orphans.claim_orphan("abc123")
    assert result["owner"] == "moectf/alice"
    assert ownership_store.get_owner_override("abc123") == "moectf/alice"


def test_list_orphans_requires_admin(monkeypatch):
    monkeypatch.setattr(orphans.identity, "scope_active", lambda: True)
    with pytest.raises(ValidationError):
        orphans.list_orphans()


def test_list_orphans_admin(ownership_tmpdir, monkeypatch):
    orphan = MagicMock()
    orphan.id = "o1"
    orphan.name = "orphan-1"
    orphan.status = "running"
    orphan.attrs = {"Config": {"Labels": {"moegate.managed": "true"}}}

    owned = MagicMock()
    owned.id = "o2"
    owned.name = "owned-1"
    owned.status = "running"
    owned.attrs = {
        "Config": {"Labels": {"moegate.managed": "true", "moegate.owner": "moectf/bob"}}
    }

    client = MagicMock()
    client.containers.list.return_value = [orphan, owned]
    monkeypatch.setattr(orphans, "ensure_client", lambda: client)
    monkeypatch.setattr(orphans.identity, "scope_active", lambda: False)

    payload = orphans.list_orphans()
    assert payload["total"] == 1
    assert payload["containers"][0]["id"] == "o1"
