import json

import pytest

import services.runtime_store as runtime_store
from config import config


@pytest.fixture
def runtime_base_dir(tmp_path, monkeypatch):
    base_dir = tmp_path / "containers"
    base_dir.mkdir()
    monkeypatch.setattr(config, "ALLOWED_BASE_DIR", str(base_dir))
    monkeypatch.setattr(config, "RUNTIME_STORE_PERSIST", False)
    runtime_store._backend = None
    runtime_store.capture_boot_snapshot()
    yield base_dir
    runtime_store._backend = None


def test_boot_snapshot_captures_startup_values(runtime_base_dir):
    snapshot = runtime_store.get_boot_snapshot()
    assert "MAX_CONTAINERS" in snapshot
    assert snapshot["MAX_CONTAINERS"] == runtime_store.get("MAX_CONTAINERS")


def test_runtime_store_set_updates_config(runtime_base_dir):
    original = runtime_store.get("MAX_CONTAINERS")
    runtime_store.set("MAX_CONTAINERS", original + 1)
    assert runtime_store.get("MAX_CONTAINERS") == original + 1
    runtime_store.set("MAX_CONTAINERS", original)


def test_runtime_store_rejects_unknown_field(runtime_base_dir):
    with pytest.raises(KeyError):
        runtime_store.set("NOT_A_RUNTIME_FIELD", 1)


def test_file_backend_persists_and_reloads(runtime_base_dir, monkeypatch):
    monkeypatch.setattr(config, "RUNTIME_STORE_PERSIST", True)
    runtime_store._backend = None
    runtime_store.capture_boot_snapshot()
    runtime_store.reset_session()

    boot_max_renew = runtime_store.get_boot_snapshot()["MAX_RENEW_TIMES"]
    persisted_value = boot_max_renew + 1
    runtime_store.set("MAX_RENEW_TIMES", persisted_value)
    settings_path = runtime_base_dir / ".moegate" / "runtime_settings.json"
    assert settings_path.is_file()

    payload = json.loads(settings_path.read_text(encoding="utf-8"))
    assert payload["MAX_RENEW_TIMES"] == persisted_value

    monkeypatch.setattr(config, "MAX_RENEW_TIMES", boot_max_renew)
    runtime_store._backend = None
    runtime_store.capture_boot_snapshot()
    assert runtime_store.get_boot_snapshot()["MAX_RENEW_TIMES"] == boot_max_renew
    runtime_store.reload_from_backend()
    assert runtime_store.get("MAX_RENEW_TIMES") == persisted_value


def test_reset_session_restores_boot_values(runtime_base_dir, monkeypatch):
    monkeypatch.setattr(config, "RUNTIME_STORE_PERSIST", True)
    runtime_store._backend = None
    runtime_store.capture_boot_snapshot()
    boot_value = runtime_store.get_boot_snapshot()["WEBUI_POLL_INTERVAL_SEC"]

    runtime_store.set("WEBUI_POLL_INTERVAL_SEC", boot_value + 5)
    runtime_store.reset_session()
    assert runtime_store.get("WEBUI_POLL_INTERVAL_SEC") == boot_value

    settings_path = runtime_base_dir / ".moegate" / "runtime_settings.json"
    payload = json.loads(settings_path.read_text(encoding="utf-8"))
    assert payload["WEBUI_POLL_INTERVAL_SEC"] == boot_value


def test_restore_persisted_keeps_saved_values(runtime_base_dir, monkeypatch):
    monkeypatch.setattr(config, "RUNTIME_STORE_PERSIST", True)
    runtime_store._backend = None
    runtime_store.capture_boot_snapshot()
    boot_value = runtime_store.get_boot_snapshot()["WEBUI_POLL_INTERVAL_SEC"]
    saved_value = boot_value + 7

    runtime_store.set("WEBUI_POLL_INTERVAL_SEC", saved_value)
    monkeypatch.setattr(config, "WEBUI_POLL_INTERVAL_SEC", boot_value)
    runtime_store._backend = None
    runtime_store.capture_boot_snapshot()

    restored = runtime_store.restore_persisted()
    assert restored["WEBUI_POLL_INTERVAL_SEC"] == saved_value
    assert runtime_store.get("WEBUI_POLL_INTERVAL_SEC") == saved_value


def test_api_allowed_ips_runtime_field(runtime_base_dir, monkeypatch):
    monkeypatch.setattr(config, "RUNTIME_STORE_PERSIST", True)
    runtime_store._backend = None
    runtime_store.set("API_ALLOWED_IPS", ["127.0.0.1", "10.0.0.0/8"])
    assert config.API_ALLOWED_IPS == ["127.0.0.1", "10.0.0.0/8"]
    assert len(config.API_ALLOWED_NETWORKS) == 2

    settings_path = runtime_base_dir / ".moegate" / "runtime_settings.json"
    payload = json.loads(settings_path.read_text(encoding="utf-8"))
    assert payload["API_ALLOWED_IPS"] == ["127.0.0.1", "10.0.0.0/8"]


def test_set_many_is_atomic_against_concurrent_sets(runtime_base_dir, monkeypatch):
    """并发改不同字段时，后写不能用旧快照盖掉先写。"""
    import threading

    monkeypatch.setattr(config, "RUNTIME_STORE_PERSIST", True)
    runtime_store._backend = None
    runtime_store.reset_session()

    barrier = threading.Barrier(2)
    errors = []

    def writer_a():
        try:
            barrier.wait(timeout=5)
            runtime_store.set_many({"MAX_CONTAINERS": 42})
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    def writer_b():
        try:
            barrier.wait(timeout=5)
            runtime_store.set_many({"WEBUI_POLL_INTERVAL_SEC": 99})
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=writer_a), threading.Thread(target=writer_b)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert errors == []
    assert runtime_store.get("MAX_CONTAINERS") == 42
    assert runtime_store.get("WEBUI_POLL_INTERVAL_SEC") == 99
    payload = json.loads(
        (runtime_base_dir / ".moegate" / "runtime_settings.json").read_text(encoding="utf-8")
    )
    assert payload["MAX_CONTAINERS"] == 42
    assert payload["WEBUI_POLL_INTERVAL_SEC"] == 99
