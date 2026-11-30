"""Compose 网络别名、取证配额、审计独立落盘的回归测试。"""
import logging
import os

from config import config
from services.container import tap
from services.container.container_create import build_container_create_kwargs
from utils.capture_store import reset_capture_stores


def test_compose_service_alias_is_registered():
    kwargs = build_container_create_kwargs(
        image="img:1",
        name="container-1",
        ports={},
        network="project_net",
        network_aliases=["api", "  "],
    )

    assert kwargs["network"] == "project_net"
    endpoint = kwargs["networking_config"]["project_net"]
    assert endpoint["Aliases"] == ["api"]


def test_no_aliases_keeps_plain_network_kwargs():
    kwargs = build_container_create_kwargs(
        image="img:1",
        name="container-1",
        ports={},
        network="project_net",
    )

    assert kwargs["network"] == "project_net"
    assert "networking_config" not in kwargs


def test_capture_quota_removes_oldest_and_skips_active(tmp_path, monkeypatch):
    monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DIR", str(tmp_path))
    monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_QUOTA_MB", 1)
    monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_HOST_DIR", None)
    monkeypatch.setattr(tap, "ensure_client", lambda: None)
    monkeypatch.setattr(tap, "_active_capture_keys", lambda client: {"active"})
    reset_capture_stores()

    idle = tmp_path / "idle"
    idle.mkdir()
    old_file = idle / "traffic-1000.pcap0"
    new_file = idle / "traffic-2000.pcap0"
    old_file.write_bytes(b"x" * (600 * 1024))
    new_file.write_bytes(b"x" * (600 * 1024))
    os.utime(old_file, (1000, 1000))
    os.utime(new_file, (2000, 2000))

    active = tmp_path / "active"
    active.mkdir()
    active_file = active / "traffic-3000.pcap0"
    active_file.write_bytes(b"x" * (2 * 1024 * 1024))

    removed = tap.enforce_capture_quota()

    assert removed == 1
    assert not old_file.exists()
    assert new_file.exists()
    # 正在录制的目录整组跳过，避免删掉 tcpdump 打开的文件
    assert active_file.exists()


def test_capture_quota_disabled_keeps_files(tmp_path, monkeypatch):
    monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_DIR", str(tmp_path))
    monkeypatch.setattr(tap.config, "TRAFFIC_CAPTURE_QUOTA_MB", 0)
    monkeypatch.setattr(tap, "ensure_client", lambda: None)
    monkeypatch.setattr(tap, "_active_capture_keys", lambda client: set())

    directory = tmp_path / "idle"
    directory.mkdir()
    path = directory / "traffic-1.pcap0"
    path.write_bytes(b"x" * (2 * 1024 * 1024))

    assert tap.enforce_capture_quota() == 0
    assert path.exists()


def test_audit_log_file_is_separate_and_survives_warning_level(tmp_path, monkeypatch):
    from core.logging import configure_logging

    audit_path = tmp_path / "audit.log"
    original = (config.AUDIT_LOG_FILE, config.LOG_FILE, config.LOG_LEVEL)
    monkeypatch.setattr(config, "AUDIT_LOG_FILE", str(audit_path))
    monkeypatch.setattr(config, "LOG_FILE", None)
    monkeypatch.setattr(config, "LOG_LEVEL", "WARNING")
    audit_logger = logging.getLogger("moegate.audit")
    try:
        configure_logging()
        audit_logger.info("audit-event %s", "ok")
        for handler in audit_logger.handlers:
            handler.flush()
        content = audit_path.read_text(encoding="utf-8")
        assert "audit-event ok" in content
    finally:
        for handler in list(audit_logger.handlers):
            if getattr(handler, "_moegate_audit_sink", False):
                audit_logger.removeHandler(handler)
                handler.close()
        audit_logger.propagate = True
        config.AUDIT_LOG_FILE, config.LOG_FILE, config.LOG_LEVEL = original
        configure_logging()
