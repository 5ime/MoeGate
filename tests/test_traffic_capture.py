"""流量取证（Traffic Tap）与 pcap 摘要测试。"""
import struct

import pytest

from core.exceptions import ValidationError
from services.container import tap
from utils import pcap_summary


def _ipv4_tcp_frame(payload: bytes, src: str = "172.17.0.1", dst: str = "172.17.0.2", seq: int = 1) -> bytes:
    tcp = struct.pack("!HHIIBBHHH", 40000, 80, seq, 1, 0x50, 0x18, 8192, 0, 0)
    total_len = 20 + len(tcp) + len(payload)
    ip = struct.pack(
        "!BBHHHBBH4s4s",
        0x45, 0, total_len, 1, 0x4000, 64, 6, 0,
        bytes(int(part) for part in src.split(".")),
        bytes(int(part) for part in dst.split(".")),
    )
    eth = b"\xaa" * 6 + b"\xbb" * 6 + struct.pack("!H", 0x0800)
    return eth + ip + tcp + payload


def _sll_frame(payload: bytes, seq: int = 1) -> bytes:
    header = struct.pack("!HHH", 0, 1, 6) + b"\x00" * 8 + struct.pack("!H", 0x0800)
    frame = _ipv4_tcp_frame(payload, seq=seq)
    return header + frame[14:]


def _write_pcap(path, frames, linktype: int = 1, base_ts: int = 1000) -> None:
    header = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, linktype)
    blocks = []
    for index, frame in enumerate(frames):
        ts_usec = index * 50000
        blocks.append(struct.pack("<IIII", base_ts, ts_usec, len(frame), len(frame)))
        blocks.append(frame)
    path.write_bytes(header + b"".join(blocks))


def _http(method: str, target: str, ua: str) -> bytes:
    return (
        f"{method} {target} HTTP/1.1\r\n"
        f"Host: target.local\r\n"
        f"User-Agent: {ua}\r\n"
        "\r\n"
    ).encode()


class FakeContainer:
    """默认代表一台本平台下发的靶机（moegate.managed=true）。"""

    def __init__(self, container_id="cid", name="student-1", labels=None, status="running"):
        self.id = container_id
        self.name = name
        self.status = status
        self.started = False
        if labels is None:
            labels = {"moegate.managed": "true"}
        self.attrs = {"Config": {"Labels": labels}}

    def start(self):
        self.started = True

    def reload(self):
        return None


class FakeContainersApi:
    def __init__(self, containers=None, taps=None):
        self._containers = {item.id: item for item in (containers or [])}
        self._taps = taps or []
        self.create_kwargs = []

    def get(self, container_id):
        if container_id not in self._containers:
            raise RuntimeError("not found")
        return self._containers[container_id]

    def list(self, all=False, filters=None):  # noqa: A002 - Docker SDK 签名
        return list(self._taps)

    def create(self, **kwargs):
        self.create_kwargs.append(kwargs)
        return FakeContainer(container_id="tap-created")


class FakeImagesApi:
    def __init__(self):
        self.built = []

    def get(self, name):
        return object()

    def build(self, **kwargs):
        self.built.append(kwargs)
        return None


class FakeClient:
    def __init__(self, containers=None, taps=None):
        self.containers = FakeContainersApi(containers=containers, taps=taps)
        self.images = FakeImagesApi()


class TestStartTap:
    def _enable(self, tmp_path, monkeypatch):
        monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", True)
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DEFAULT", True)
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DIR", str(tmp_path))
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_VOLUME", "moegate-captures")
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_HOST_DIR", None)

    def test_sidecar_shares_target_netns(self, tmp_path, monkeypatch):
        self._enable(tmp_path, monkeypatch)
        client = FakeClient()
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        result = tap.start_tap(FakeContainer(
            container_id="target1234567890",
            name="student-1",
            labels={"moegate.container_name": "student-1"},
        ))

        kwargs = client.containers.create_kwargs[0]
        assert kwargs["network_mode"] == "container:target1234567890"
        assert kwargs["cap_add"] == ["NET_ADMIN", "NET_RAW"]
        assert kwargs["labels"][tap.TAP_LABEL] == "true"
        # 绝不能写成受管容器，否则会占用学生配额
        assert kwargs["labels"]["moegate.managed"] == "false"
        assert kwargs["volumes"] == {"moegate-captures": {"bind": "/capture", "mode": "rw"}}
        # 卷模式下整卷挂在 /capture，必须自己落到 <capture_key>/ 子目录
        script = kwargs["command"][-1]
        assert kwargs["command"][0] == "sh"
        assert script.startswith("mkdir -p /capture/student-1 ")
        assert "-w /capture/student-1/traffic-" in script
        assert "exec tcpdump -i any" in script
        assert "-C 64" in script and "-W 8" in script
        assert result["capture_key"] == "student-1"
        assert result["basename"].startswith("traffic-")

    def test_volume_mode_reads_back_from_capture_key_subdir(self, tmp_path, monkeypatch):
        """卷模式下 sidecar 写进 /capture/<key>/，MoeGate 必须按同一布局读回来。"""
        self._enable(tmp_path, monkeypatch)
        client = FakeClient()
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        tap.start_tap(FakeContainer(
            container_id="target1234567890",
            labels={"moegate.container_name": "student-1"},
        ))

        # 模拟 sidecar 在容器内 /capture/student-1/ 落盘，MoeGate 侧对应 <root>/student-1/
        (tmp_path / "student-1").mkdir(parents=True, exist_ok=True)
        (tmp_path / "student-1" / "traffic-1730000000.pcap0").write_bytes(b"abc")

        assert [p.name for p in tap.capture_files("student-1")] == ["traffic-1730000000.pcap0"]

    def test_disabled_returns_none_without_touching_docker(self, tmp_path, monkeypatch):
        self._enable(tmp_path, monkeypatch)
        monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", False)
        client = FakeClient()
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        assert tap.start_tap(FakeContainer()) is None
        assert client.containers.create_kwargs == []

    def test_failure_is_swallowed(self, tmp_path, monkeypatch):
        self._enable(tmp_path, monkeypatch)

        class BrokenClient(FakeClient):
            def __init__(self):
                super().__init__()
                self.images = None  # 触发 ensure_tap_image 异常

        monkeypatch.setattr(tap, "ensure_client", lambda: BrokenClient())

        assert tap.start_tap(FakeContainer()) is None

    def test_host_dir_mode_binds_host_directory(self, tmp_path, monkeypatch):
        self._enable(tmp_path, monkeypatch)
        host_dir = tmp_path / "captures-host"
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_HOST_DIR", str(host_dir))
        client = FakeClient()
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        tap.start_tap(FakeContainer(labels={"moegate.container_name": "student-1"}))

        volumes = client.containers.create_kwargs[0]["volumes"]
        assert list(volumes) == [str(host_dir / "student-1")]
        assert volumes[str(host_dir / "student-1")]["bind"] == "/capture"
        assert (host_dir / "student-1").is_dir()

    def test_host_dir_mode_reads_back_from_host(self, tmp_path, monkeypatch):
        """宿主机目录模式下，写进去的 pcap 必须能按同一路径读回来。"""
        self._enable(tmp_path, monkeypatch)
        host_dir = tmp_path / "captures-host"
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_HOST_DIR", str(host_dir))
        client = FakeClient()
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        tap.start_tap(FakeContainer(
            container_id="target1234567890",
            labels={"moegate.container_name": "student-1"},
        ))

        # sidecar 写入容器内的 /capture，宿主机侧对应 host_dir/student-1
        (host_dir / "student-1" / "traffic-1730000000.pcap0").write_bytes(b"abc")

        assert tap.capture_dir("student-1") == host_dir / "student-1"
        assert [p.name for p in tap.capture_files("student-1")] == ["traffic-1730000000.pcap0"]

    def test_volume_mode_reads_container_mount_path(self, tmp_path, monkeypatch):
        """Docker 卷模式下仍按 TRAFFIC_CAPTURE_DIR（容器内挂载点）读取。"""
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_HOST_DIR", None)
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DIR", str(tmp_path))

        assert tap.capture_root() == tmp_path
        assert tap.capture_dir("student-1") == tmp_path / "student-1"


class TestPcapSummary:
    def test_parses_http_requests_from_ethernet(self, tmp_path):
        frames = [
            _ipv4_tcp_frame(_http("GET", "/index.php", "Mozilla/5.0"), seq=1),
            _ipv4_tcp_frame(_http("GET", "/admin.php", "python-requests/2.31.0"), seq=1001),
            _ipv4_tcp_frame(_http("POST", "/upload.php", "python-requests/2.31.0"), seq=2001),
        ]
        pcap_file = tmp_path / "traffic-1.pcap0"
        _write_pcap(pcap_file, frames)

        summary = pcap_summary.summarize_files([str(pcap_file)])

        assert summary["packets"] == 3
        assert [item["path"] for item in summary["http_requests"]] == [
            "/index.php", "/admin.php", "/upload.php"
        ]
        assert summary["signals"]["total_http_requests"] == 3
        assert "python-requests/2.31.0" in summary["signals"]["automation_user_agents"]
        assert summary["signals"]["automation_clients"] == ["172.17.0.1"]
        assert summary["signals"]["min_median_request_interval_ms"] == pytest.approx(50.0, abs=1.0)

    def test_parses_linux_sll_frames_used_by_tcpdump_any(self, tmp_path):
        pcap_file = tmp_path / "traffic-2.pcap0"
        _write_pcap(pcap_file, [_sll_frame(_http("GET", "/flag", "curl/8.0"))], linktype=113)

        summary = pcap_summary.summarize_files([str(pcap_file)])

        assert summary["packets"] == 1
        assert summary["http_requests"][0]["path"] == "/flag"
        assert summary["http_requests"][0]["user_agent"] == "curl/8.0"

    def test_truncated_flag_when_packet_budget_exhausted(self, tmp_path):
        frames = [_ipv4_tcp_frame(_http("GET", f"/p{i}", "Mozilla/5.0"), seq=i * 1000 + 1) for i in range(5)]
        pcap_file = tmp_path / "traffic-3.pcap0"
        _write_pcap(pcap_file, frames)

        summary = pcap_summary.summarize_files([str(pcap_file)], max_packets=2)

        assert summary["packets"] == 2
        assert summary["truncated"] is True

    def test_rejects_non_pcap_file(self, tmp_path):
        broken = tmp_path / "traffic-4.pcap0"
        broken.write_bytes(b"not a pcap file at all")

        # 解析失败不抛给调用方，而是记录在 parse_errors 里
        summary = pcap_summary.summarize_files([str(broken)])

        assert summary["packets"] == 0
        assert summary["parse_errors"]

    def test_reader_raises_on_invalid_magic(self, tmp_path):
        broken = tmp_path / "traffic-5.pcap0"
        broken.write_bytes(b"not a pcap file at all")

        with open(broken, "rb") as handle:
            with pytest.raises(pcap_summary.PcapFormatError):
                pcap_summary._read_records(handle, 10)

    def test_missing_file_is_reported_not_raised(self, tmp_path):
        summary = pcap_summary.summarize_files([str(tmp_path / "absent.pcap0")])

        assert summary["packets"] == 0
        assert summary["parse_errors"]


class TestCaptureKeys:
    def test_single_container_uses_container_name(self):
        container = FakeContainer(name="3f2a-uuid", labels={"moegate.container_name": "3f2a-uuid"})

        assert tap.resolve_capture_key(container) == "3f2a-uuid"

    def test_compose_container_groups_by_project_and_service(self):
        container = FakeContainer(
            labels={
                "moegate.container_name": "random-service-uuid",
                "moegate.compose_project_id": "student-uid",
                "moegate.compose_service": "web",
            }
        )

        assert tap.resolve_capture_key(container) == "student-uid__web"

    def test_key_is_sanitized(self):
        container = FakeContainer(labels={"moegate.container_name": "../../etc/passwd"})
        key = tap.resolve_capture_key(container)

        assert "/" not in key
        assert not key.startswith(".")
        assert key == "etc_passwd"


class TestResolveCaptureFile:
    def _prepare(self, tmp_path, monkeypatch):
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DIR", str(tmp_path))
        directory = tap.capture_dir("student-1")
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / "traffic-1730000000.pcap0"
        target.write_bytes(b"x")
        tap_container = FakeContainer(
            container_id="tap-1",
            labels={tap.TAP_KEY_LABEL: "student-1", tap.TAP_LABEL: "true"},
        )
        client = FakeClient(containers=[FakeContainer()], taps=[tap_container])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)
        return target

    def test_returns_existing_file(self, tmp_path, monkeypatch):
        target = self._prepare(tmp_path, monkeypatch)

        assert tap.resolve_capture_file("cid", "traffic-1730000000.pcap0") == target

    def test_rejects_traversal(self, tmp_path, monkeypatch):
        self._prepare(tmp_path, monkeypatch)

        assert tap.resolve_capture_file("cid", "../traffic-1730000000.pcap0") is None
        assert tap.resolve_capture_file("cid", "/etc/passwd") is None

    def test_rejects_unknown_name(self, tmp_path, monkeypatch):
        self._prepare(tmp_path, monkeypatch)

        assert tap.resolve_capture_file("cid", "other.pcap0") is None


class TestCaptureStatus:
    def test_reports_files_and_total_size(self, tmp_path, monkeypatch):
        monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", True)
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DIR", str(tmp_path))
        directory = tap.capture_dir("student-1")
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "traffic-1730000000.pcap0").write_bytes(b"abc")
        (directory / "traffic-1730000000.pcap1").write_bytes(b"de")

        client = FakeClient(
            containers=[FakeContainer()],
            taps=[FakeContainer(container_id="tap-1", labels={tap.TAP_KEY_LABEL: "student-1"})],
        )
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        status = tap.get_capture_status("cid")

        assert status["running"] is True
        assert status["capture_key"] == "student-1"
        assert [item["name"] for item in status["files"]] == [
            "traffic-1730000000.pcap0",
            "traffic-1730000000.pcap1",
        ]
        assert status["total_bytes"] == 5

    def test_disabled_returns_minimal_payload(self, monkeypatch):
        monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", False)

        status = tap.get_capture_status("cid")

        assert status["enabled"] is False
        assert status["files"] == []

    def test_hint_explains_unreadable_root_while_recording(self, tmp_path, monkeypatch):
        """sidecar 在跑却读不到 pcap 时，必须说清是存储没对齐，而不是"没流量"。"""
        monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", True)
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DEFAULT", True)
        # 指向一个不存在的目录：模拟 MoeGate 与 sidecar 没共享同一份存储
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DIR", str(tmp_path / "missing"))
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_HOST_DIR", None)
        client = FakeClient(
            containers=[FakeContainer()],
            taps=[FakeContainer(container_id="tap-1", labels={tap.TAP_KEY_LABEL: "student-1"})],
        )
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        status = tap.get_capture_status("cid")

        assert status["running"] is True
        assert status["readable"] is False
        assert status["storage_mode"] == "volume"
        assert "读不到" in status["hint"]
        assert "TRAFFIC_CAPTURE_HOST_DIR" in status["hint"]

    def test_hint_is_empty_when_files_exist(self, tmp_path, monkeypatch):
        monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", True)
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DEFAULT", True)
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DIR", str(tmp_path))
        directory = tap.capture_dir("student-1")
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "traffic-1730000000.pcap0").write_bytes(b"abc")
        client = FakeClient(
            containers=[FakeContainer()],
            taps=[FakeContainer(container_id="tap-1", labels={tap.TAP_KEY_LABEL: "student-1"})],
        )
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        status = tap.get_capture_status("cid")

        assert status["readable"] is True
        assert status["hint"] == ""


class TestCapturePolicy:
    """按参数控制取证：容器标签优先，缺省回落全局默认。"""

    def _enable(self, tmp_path, monkeypatch, default=True):
        monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", True)
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DEFAULT", default)
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DIR", str(tmp_path))
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_VOLUME", "moegate-captures")
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_HOST_DIR", None)

    def test_normalize_accepts_common_spellings(self):
        assert tap.normalize_capture_flag(None) is None
        assert tap.normalize_capture_flag("") is None
        assert tap.normalize_capture_flag(True) is True
        assert tap.normalize_capture_flag(False) is False
        assert tap.normalize_capture_flag("TRUE") is True
        assert tap.normalize_capture_flag(" off ") is False
        assert tap.normalize_capture_flag(0) is False
        assert tap.normalize_capture_flag(1) is True

    def test_normalize_rejects_garbage(self):
        with pytest.raises(ValueError):
            tap.normalize_capture_flag("maybe")

    def test_label_off_wins_over_global_default(self, tmp_path, monkeypatch):
        self._enable(tmp_path, monkeypatch, default=True)
        client = FakeClient()
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        container = FakeContainer(labels={tap.TAP_DECISION_LABEL: "off"})

        assert tap.capture_policy(container) == tap.POLICY_OFF
        assert tap.start_tap(container) is None
        assert client.containers.create_kwargs == []

    def test_label_on_wins_over_global_default_off(self, tmp_path, monkeypatch):
        self._enable(tmp_path, monkeypatch, default=False)
        client = FakeClient()
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        container = FakeContainer(labels={tap.TAP_DECISION_LABEL: "on"})

        assert tap.capture_policy(container) == tap.POLICY_ON
        assert tap.start_tap(container) is not None
        assert len(client.containers.create_kwargs) == 1

    def test_missing_label_falls_back_to_default(self, tmp_path, monkeypatch):
        self._enable(tmp_path, monkeypatch, default=False)
        monkeypatch.setattr(tap, "ensure_client", lambda: FakeClient())

        assert tap.capture_policy(FakeContainer()) == tap.POLICY_OFF

    def test_force_overrides_off_policy(self, tmp_path, monkeypatch):
        self._enable(tmp_path, monkeypatch, default=False)
        client = FakeClient()
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        container = FakeContainer(labels={tap.TAP_DECISION_LABEL: "off"})

        result = tap.start_tap(container, force=True)

        assert result is not None
        # 覆盖只在本次 sidecar 生效，不会改写容器标签
        assert container.attrs["Config"]["Labels"][tap.TAP_DECISION_LABEL] == "off"

    def test_manual_start_capture_forces(self, tmp_path, monkeypatch):
        self._enable(tmp_path, monkeypatch, default=False)
        client = FakeClient(containers=[
            FakeContainer(labels={tap.TAP_DECISION_LABEL: "off", "moegate.managed": "true"})
        ])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        result = tap.start_capture("cid")

        assert result["forced"] is True
        assert len(client.containers.create_kwargs) == 1

    def test_status_exposes_policy_and_requested(self, tmp_path, monkeypatch):
        self._enable(tmp_path, monkeypatch, default=False)
        client = FakeClient(containers=[
            FakeContainer(labels={tap.TAP_DECISION_LABEL: "off", "moegate.managed": "true"})
        ])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        status = tap.get_capture_status("cid")

        assert status["enabled"] is True
        assert status["policy"] == tap.POLICY_OFF
        assert status["requested"] == "off"
        assert status["running"] is False


class TestTrafficCaptureParam:
    """创建参数 -> 容器标签。"""

    def test_false_writes_off_label(self):
        from services.container.container_create import build_container_create_kwargs

        kwargs = build_container_create_kwargs(
            image="img:1", name="c1", ports={}, traffic_capture=False,
        )

        assert kwargs["labels"]["moegate.traffic_capture"] == "off"

    def test_true_writes_on_label(self):
        from services.container.container_create import build_container_create_kwargs

        kwargs = build_container_create_kwargs(
            image="img:1", name="c1", ports={}, traffic_capture=True,
        )

        assert kwargs["labels"]["moegate.traffic_capture"] == "on"

    def test_none_writes_no_label(self):
        from services.container.container_create import build_container_create_kwargs

        kwargs = build_container_create_kwargs(image="img:1", name="c1", ports={})

        assert "moegate.traffic_capture" not in kwargs["labels"]

    def test_extract_parses_param(self, monkeypatch):
        from services.container import lifecycle

        monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", True)

        assert lifecycle._validate_traffic_capture(None) is None
        assert lifecycle._validate_traffic_capture(False) is False
        assert lifecycle._validate_traffic_capture("true") is True

    def test_extract_rejects_true_when_capability_off(self, monkeypatch):
        from core.exceptions import ValidationError
        from services.container import lifecycle

        monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", False)

        with pytest.raises(ValidationError):
            lifecycle._validate_traffic_capture(True)
        # 关闭方向不需要能力支撑，应放行
        assert lifecycle._validate_traffic_capture(False) is False

    def test_extract_rejects_invalid_value(self, monkeypatch):
        from core.exceptions import ValidationError
        from services.container import lifecycle

        monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", True)

        with pytest.raises(ValidationError):
            lifecycle._validate_traffic_capture("yes-please")

    def test_resolve_service_allowlist(self):
        assert tap.resolve_service_traffic_capture(True, None, "web") is True
        assert tap.resolve_service_traffic_capture(None, None, "web") is None
        assert tap.resolve_service_traffic_capture(True, ["web"], "web") is True
        assert tap.resolve_service_traffic_capture(True, ["web"], "db") is False
        assert tap.resolve_service_traffic_capture(None, ["web"], "db") is False

    def test_parse_traffic_capture_services(self):
        from services.container import lifecycle

        assert lifecycle._parse_traffic_capture_services(None) is None
        assert lifecycle._parse_traffic_capture_services(["web", "api", "web"]) == ["web", "api"]
        assert lifecycle._parse_traffic_capture_services("web, api ;db") == ["web", "api", "db"]

    def test_parse_traffic_capture_services_rejects_empty(self):
        from core.exceptions import ValidationError
        from services.container import lifecycle

        with pytest.raises(ValidationError):
            lifecycle._parse_traffic_capture_services([])
        with pytest.raises(ValidationError):
            lifecycle._parse_traffic_capture_services(" , ")

    def test_validate_services_rejects_with_capture_off(self, monkeypatch):
        from core.exceptions import ValidationError
        from services.container import lifecycle

        monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", True)
        with pytest.raises(ValidationError, match="traffic_capture=false"):
            lifecycle._validate_traffic_capture_services(
                ["web"],
                source_mode="path",
                path="/tmp/x",
                traffic_capture=False,
            )

    def test_validate_services_rejects_image_mode(self, monkeypatch):
        from core.exceptions import ValidationError
        from services.container import lifecycle

        monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", True)
        with pytest.raises(ValidationError, match="仅适用于 Compose"):
            lifecycle._validate_traffic_capture_services(
                ["web"],
                source_mode="image",
                path=None,
                traffic_capture=True,
            )

    def test_validate_services_checks_compose_names(self, monkeypatch, tmp_path):
        from core.exceptions import ValidationError
        from services.container import lifecycle

        compose = tmp_path / "docker-compose.yml"
        compose.write_text(
            "services:\n  web:\n    image: nginx\n  db:\n    image: mysql\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", True)
        monkeypatch.setattr(lifecycle, "validate_path", lambda path: str(tmp_path))

        assert lifecycle._validate_traffic_capture_services(
            ["web"],
            source_mode="path",
            path=str(tmp_path),
            traffic_capture=True,
        ) == ["web"]

        with pytest.raises(ValidationError, match="未知 service"):
            lifecycle._validate_traffic_capture_services(
                ["cache"],
                source_mode="path",
                path=str(tmp_path),
                traffic_capture=True,
            )


class TestForensicsRequiresManagedContainer:
    """取证 sidecar 与目标共享 netns 且带 NET_ADMIN，绝不能挂到非本平台的容器上。"""

    def _enable(self, tmp_path, monkeypatch):
        monkeypatch.setattr(tap.config, "ENABLE_TRAFFIC_CAPTURE", True)
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DEFAULT", False)
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DIR", str(tmp_path))
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_VOLUME", "moegate-captures")
        monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_HOST_DIR", None)

    def _foreign_container(self):
        return FakeContainer(labels={"moegate.managed": "false"})

    def test_start_rejects_unmanaged_container(self, tmp_path, monkeypatch):
        self._enable(tmp_path, monkeypatch)
        client = FakeClient(containers=[self._foreign_container()])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        with pytest.raises(ValidationError):
            tap.start_capture("cid")
        assert client.containers.create_kwargs == []

    def test_stop_rejects_unmanaged_container(self, tmp_path, monkeypatch):
        self._enable(tmp_path, monkeypatch)
        client = FakeClient(containers=[self._foreign_container()])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        with pytest.raises(ValidationError):
            tap.stop_capture("cid")

    def test_status_rejects_unmanaged_container(self, tmp_path, monkeypatch):
        self._enable(tmp_path, monkeypatch)
        client = FakeClient(containers=[self._foreign_container()])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        with pytest.raises(ValidationError):
            tap.get_capture_status("cid")

    def test_download_rejects_unmanaged_container(self, tmp_path, monkeypatch):
        self._enable(tmp_path, monkeypatch)
        client = FakeClient(containers=[self._foreign_container()])
        monkeypatch.setattr(tap, "ensure_client", lambda: client)

        assert tap.resolve_capture_file("cid", "traffic-1730000000.pcap0") is None

