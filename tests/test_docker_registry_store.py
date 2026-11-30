import json
from pathlib import Path

from utils import docker_registry_store as store


def test_registry_crud_and_auth_match(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "_base_dir", lambda: Path(tmp_path))
    store.reset_cache_for_tests()

    created = store.create_registry(
        {
            "address": "https://ccr.ccs.tencentyun.com",
            "name": "testtest",
            "username": "alice",
            "password": "secret-pass",
            "namespace": "testname",
            "remark": "demo",
        }
    )
    assert created["address"] == "ccr.ccs.tencentyun.com"
    assert created["password_set"] is True
    assert "password" not in created
    assert created["image_prefix"] == "ccr.ccs.tencentyun.com/testname"

    listed = store.list_registries()
    assert len(listed) == 1
    assert listed[0]["id"] == created["id"]

    auth = store.find_auth_config_for_image("ccr.ccs.tencentyun.com/testname/app:latest")
    assert auth == {"username": "alice", "password": "secret-pass"}

    updated = store.update_registry(
        created["id"],
        {"remark": "updated", "password": "new-secret"},
    )
    assert updated["remark"] == "updated"

    secret = store.get_registry(created["id"], include_secrets=True)
    assert secret["password"] == "new-secret"

    path = Path(tmp_path) / ".moegate" / "docker_registries.json"
    assert path.is_file()
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["registries"][0]["password"] == "new-secret"

    assert store.delete_registry(created["id"]) is True
    assert store.list_registries() == []
    assert store.find_auth_config_for_image("ccr.ccs.tencentyun.com/testname/app:latest") is None
