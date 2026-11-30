"""流量取证生命周期回归测试：ID 归一化、停止持久化、证据留存、reconcile 自愈。"""
import re
import struct
from pathlib import Path

import pytest
from docker.errors import NotFound

from services.container import tap
from utils.capture_store import reset_capture_stores


class FakeContainer:
    def __init__(
        self,
        cid,
        name=None,
        labels=None,
        status="running",
        mounts=None,
        started="2026-11-02T00:00:10.000000000Z",
        created="2026-11-02T00:00:00.000000000Z",
    ):
        self.id = cid
        self.name = name or cid
        self.status = status
        self.removed = False
        self.start_error = False
        self.attrs = {
            "Config": {"Labels": dict(labels or {})},
            "State": {"StartedAt": started},
            "Created": created,
            "Mounts": list(mounts or []),
        }

    def reload(self):
        return None

    def start(self):
        if self.start_error:
            raise RuntimeError("tap start failed")
        self.status = "running"

    def remove(self, force=False):  # noqa: ARG002 - Docker SDK 签名
        self.removed = True
        self.status = "removed"


class FakeContainersApi:
    def __init__(self, containers=None):
        self._items = {}
        for item in containers or []:
            self._items[item.id] = item
            self._items[item.name] = item
        self.create_kwargs = []

    def get(self, container_id):
        item = self._items.get(str(container_id))
        if item is None:
            raise NotFound(f"no such container: {container_id}")
        return item

    def list(self, all=False, filters=None):  # noqa: A002 - Docker SDK 签名
        items = list({id(item): item for item in self._items.values()}.values())
        label_filters = (filters or {}).get("label") or []
        if isinstance(label_filters, str):
            label_filters = [label_filters]
        for expr in label_filters:
            key, _, value = str(expr).partition("=")
            items = [
                item
                for item in items
                if item.attrs.get("Config", {}).get("Labels", {}).get(key) == value
            ]
        return items

    def create(self, **kwargs):
        self.create_kwargs.append(kwargs)
        self._next = getattr(self, "_next", 0) + 1
        item = FakeContainer(
            f"tap-created-{self._next}",
            name=kwargs.get("name") or f"tap-created-{self._next}",
            labels=kwargs.get("labels") or {},
            status="created",
        )
        self._items[item.id] = item
        self._items[item.name] = item
        self.last_created = item
        return item


class FakeImagesApi:
    def get(self, name):
        return object()

    def build(self, **kwargs):  # pragma: no cover - 仅在镜像缺失时调用
        return None


class FakeClient:
    def __init__(self, containers=None):
        self.containers = FakeContainersApi(containers)
        self.images = FakeImagesApi()


@pytest.fixture(autouse=True)
def _capture_env(tmp_path, monkeypatch):
    monkeypatch.setattr(tap.config, "ALLOWED_BASE_DIR", str(tmp_path))
    monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", True)
    monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DEFAULT", True)
    monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_VOLUME", "moegate-captures")
    monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_HOST_DIR", None)
    monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DIR", str(tmp_path / "captures"))
    monkeypatch.setattr(tap, "_wait_until_running", lambda sidecar, timeout=2.0: True)
    reset_capture_stores()
    yield
    reset_capture_stores()


def _managed(
    cid="a" * 64,
    name="uuid-1",
    started="2026-11-02T00:00:10.000000000Z",
    created="2026-11-02T00:00:00.000000000Z",
    **labels,
):
    merged = {"moegate.managed": "true"}
    merged.update(labels)
    return FakeContainer(cid, name=name, labels=merged, started=started, created=created)


def _tap_for(target, cid="tap-1", status="running", key="uuid-1"):
    return FakeContainer(
        cid,
        name=f"moegate-tap-{target.id[:12]}",
        labels={
            tap.TAP_LABEL: "true",
            tap.TAP_TARGET_LABEL: target.id,
            tap.TAP_KEY_LABEL: key,
            "moegate.managed": "false",
        },
        status=status,
    )


def _write_capture_file(root, key, name="traffic-123.pcap0", data=None):
    directory = Path(root) / key
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_bytes(data if data is not None else _pcap_bytes())
    return path


def _pcap_bytes() -> bytes:
    header = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)
    return header


class TestTapIdentityResolution:
    def test_status_by_container_uuid_reports_running_tap(self, monkeypatch):
        target = _managed()
        tap_container = _tap_for(target)
        client = FakeClient([target, tap_container])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        status = tap.get_capture_status("uuid-1")

        assert status["target_exists"] is True
        assert status["running"] is True
        assert status["tap_container_id"] == "tap-1"

    def test_stop_tap_resolves_uuid_to_docker_id(self, monkeypatch):
        target = _managed()
        tap_container = _tap_for(target)
        client = FakeClient([target, tap_container])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        removed = tap.stop_tap("uuid-1")

        assert removed == 1
        assert tap_container.removed is True

    def test_full_docker_id_still_works(self, monkeypatch):
        target = _managed()
        tap_container = _tap_for(target)
        client = FakeClient([target, tap_container])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        assert tap.stop_tap(target.id) == 1


class TestStopIsDurable:
    def test_stop_capture_prevents_reconcile_from_recording_again(self, monkeypatch):
        target = _managed()
        client = FakeClient([target])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        result = tap.stop_capture("uuid-1")
        assert result["stopped_taps"] == 0

        tap.reconcile_taps()

        assert client.containers.create_kwargs == []

    def test_stopped_flag_is_reported_in_status(self, monkeypatch):
        target = _managed()
        client = FakeClient([target])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        tap.stop_capture("uuid-1")
        status = tap.get_capture_status("uuid-1")

        assert status["stopped"] is True
        assert "已由管理员停止" in status["hint"]

    def test_manual_start_clears_stopped_marker(self, monkeypatch):
        target = _managed()
        client = FakeClient([target])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        tap.stop_capture("uuid-1")
        started = tap.start_capture("uuid-1")

        assert started["capture_key"] == "uuid-1"
        assert len(client.containers.create_kwargs) == 1
        assert tap.get_capture_store().is_stopped("uuid-1", target.id) is False

    def test_new_container_with_same_name_starts_fresh(self, monkeypatch):
        """同一 uid 重建的新容器（新 Docker ID）不应继承上一轮的停止状态。"""
        old = _managed(cid="o" * 64)
        client = FakeClient([old])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)
        tap.stop_capture("uuid-1")

        new = _managed(cid="n" * 64)
        client = FakeClient([new])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        assert tap.start_tap(new) is not None


class TestRetainedEvidence:
    def test_status_and_download_after_container_destroyed(self, monkeypatch):
        path = _write_capture_file(_tmp_root(), "uuid-1")
        store = tap.get_capture_store()
        store.record("a" * 64, "uuid-1", "uuid-1")

        client = FakeClient([])  # 容器与 sidecar 都没了
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        status = tap.get_capture_status("uuid-1")
        assert status["capture_key"] == "uuid-1"
        assert status["target_exists"] is False
        assert [item["name"] for item in status["files"]] == ["traffic-123.pcap0"]
        assert status["hint"] == ""

        resolved = tap.resolve_capture_file("uuid-1", "traffic-123.pcap0")
        assert resolved == path

    def test_summary_surfaces_parse_errors_instead_of_ok(self, monkeypatch, tmp_path):
        _write_capture_file(_tmp_root(), "uuid-1", data=b"not a pcap")
        tap.get_capture_store().record("a" * 64, "uuid-1", "uuid-1")
        monkeypatch.setattr(tap, "ensure_client", lambda: FakeClient([]))

        result = tap.get_capture_summary("uuid-1")

        assert result["summary"] is not None
        assert "无法解析" in result["message"]

    def test_unknown_capture_returns_no_record(self, monkeypatch):
        monkeypatch.setattr(tap, "ensure_client", lambda: FakeClient([]))

        result = tap.get_capture_summary("ghost")
        assert result["summary"] is None
        assert "没有取证记录" in result["message"]


def _tmp_root():
    from config import config

    return Path(str(config.TRAFFIC_CAPTURE_DIR))


class TestVolumeResolution:
    def test_uses_moe_gate_actual_mount_name(self, monkeypatch, tmp_path):
        me = FakeContainer(
            "me-id",
            name="moegate",
            labels={},
            mounts=[{
                "Type": "volume",
                "Destination": str(tap.config.TRAFFIC_CAPTURE_DIR),
                "Name": "moegate_moegate-captures",
            }],
        )
        target = _managed()
        client = FakeClient([target, me])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)
        monkeypatch.setattr(tap.socket, "gethostname", lambda: "moegate")

        tap.start_tap(target)

        volumes = client.containers.create_kwargs[0]["volumes"]
        assert list(volumes) == ["moegate_moegate-captures"]


class TestReconcileSelfHealing:
    def test_exited_tap_is_removed_and_recreated(self, monkeypatch):
        target = _managed()
        dead_tap = _tap_for(target, cid="tap-dead", status="exited")
        client = FakeClient([target, dead_tap])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        tap.reconcile_taps()

        assert dead_tap.removed is True
        assert len(client.containers.create_kwargs) == 1

    def test_stale_netns_tap_is_rebuilt(self, monkeypatch):
        target = _managed(started="2026-11-02T00:01:00.000000000Z")
        stale = _tap_for(target, cid="tap-old", status="running")
        stale.attrs["Created"] = "2026-11-02T00:00:00.000000000Z"
        client = FakeClient([target, stale])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        tap.reconcile_taps()

        assert stale.removed is True
        assert len(client.containers.create_kwargs) == 1

    def test_failed_start_does_not_leak_created_container(self, monkeypatch):
        target = _managed()
        client = FakeClient([target])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        original_create = client.containers.create

        def create_then_fail(**kwargs):
            item = original_create(**kwargs)
            item.start_error = True
            return item

        client.containers.create = create_then_fail

        assert tap.start_tap(target) is None
        assert client.containers.last_created.removed is True

    def test_prune_runs_even_when_capture_disabled(self, monkeypatch):
        calls = []
        monkeypatch.setattr(tap, "prune_captures", lambda force=False: calls.append(force) or 0)
        monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", False)

        tap.reconcile_taps()

        assert calls, "关闭取证能力后仍必须清理历史 pcap"


class TestHintsAndNaming:
    def test_hint_does_not_claim_wont_record_while_running(self, monkeypatch):
        target = _managed(**{tap.TAP_DECISION_LABEL: "off"})
        tap_container = _tap_for(target)
        client = FakeClient([target, tap_container])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        status = tap.get_capture_status("uuid-1")

        assert status["running"] is True
        assert "策略为 off" not in status["hint"]

    def test_retained_files_have_no_warning_hint(self, monkeypatch):
        _write_capture_file(_tmp_root(), "uuid-1")
        tap.get_capture_store().record("a" * 64, "uuid-1", "uuid-1")
        monkeypatch.setattr(tap, "ensure_client", lambda: FakeClient([]))

        assert tap.get_capture_status("uuid-1")["hint"] == ""

    def test_capture_filename_regex_accepts_old_and_new_names(self):
        for name in (
            "traffic-1793604253.pcap0",
            "traffic-1793604253123-a1b2c3.pcap0",
            "traffic-1793604253123-a1b2c3.pcap7",
        ):
            assert re.match(tap._CAPTURE_FILE_RE, name), name
        for name in ("traffic-x.pcap0", "../traffic-1.pcap0", "other.pcap0"):
            assert not re.match(tap._CAPTURE_FILE_RE, name), name

    def test_basename_has_subsecond_entropy(self, monkeypatch):
        target = _managed()
        client = FakeClient([target])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)
        fixed = 1793604253
        monkeypatch.setattr(tap.time, "time", lambda: float(fixed))
        monkeypatch.setattr(tap.time, "time_ns", lambda: fixed * 1_000_000_000)

        first = tap.start_tap(target)
        second = tap.start_tap(target)

        assert first["basename"] != second["basename"]


def test_forensics_volume_mismatch_is_detected(monkeypatch, tmp_path):
    """卷名不一致时，状态里应能看出 MoeGate 读不到取证根目录。"""
    monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DIR", str(tmp_path / "missing"))
    target = _managed()
    tap_container = _tap_for(target)
    client = FakeClient([target, tap_container])
    monkeypatch.setattr(tap, "ensure_client", lambda: client)

    status = tap.get_capture_status("uuid-1")

    assert status["readable"] is False
    assert "读不到" in status["hint"]
