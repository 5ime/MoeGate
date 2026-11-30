"""WebUI 静态资源构建信息校验测试。"""
import json
import os

from utils.static_assets import BUILD_INFO_FILENAME, load_static_build_info, verify_static_build_info


def test_load_static_build_info(tmp_path):
    info_path = tmp_path / BUILD_INFO_FILENAME
    info_path.write_text(json.dumps({"version": "1.0.0", "built_at": "2026-01-01T00:00:00Z"}), encoding="utf-8")
    data = load_static_build_info(str(tmp_path))
    assert data["version"] == "1.0.0"


def test_load_static_build_info_missing(tmp_path):
    assert load_static_build_info(str(tmp_path)) is None


def test_verify_static_build_info_no_warning_when_present(tmp_path, caplog):
    (tmp_path / "index.html").write_text("<html></html>", encoding="utf-8")
    (tmp_path / BUILD_INFO_FILENAME).write_text(
        json.dumps({"version": "0.1.0", "built_at": "2026-01-01T00:00:00Z"}),
        encoding="utf-8",
    )
    verify_static_build_info(str(tmp_path))
    assert not any("缺少" in record.message for record in caplog.records)


def test_verify_static_build_info_warns_when_missing(tmp_path, caplog):
    (tmp_path / "index.html").write_text("<html></html>", encoding="utf-8")
    verify_static_build_info(str(tmp_path))
    assert any(BUILD_INFO_FILENAME in record.message for record in caplog.records)
