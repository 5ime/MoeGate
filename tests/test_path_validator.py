"""utils/path_validator 安全路径校验单测。"""
import os

import pytest

from config import config
from core.exceptions import InvalidPathError
from utils.path_validator import validate_path


@pytest.fixture
def allowed_base(tmp_path, monkeypatch):
    base_dir = tmp_path / "containers"
    base_dir.mkdir()
    allowed_file = base_dir / "demo" / "Dockerfile"
    allowed_file.parent.mkdir()
    allowed_file.write_text("FROM alpine", encoding="utf-8")
    monkeypatch.setattr(config, "ALLOWED_BASE_DIR", str(base_dir))
    monkeypatch.setattr(config, "DEBUG", True)
    return base_dir


def test_validate_path_rejects_empty(allowed_base):
    with pytest.raises(InvalidPathError, match="不能为空"):
        validate_path("")


def test_validate_path_rejects_parent_traversal(allowed_base, tmp_path):
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    outside_file = outside_dir / "Dockerfile"
    outside_file.write_text("FROM alpine", encoding="utf-8")

    with pytest.raises(InvalidPathError, match="必须在允许的目录下"):
        validate_path("../outside/Dockerfile")


def test_validate_path_accepts_parent_segment_within_allowed_base(allowed_base):
    resolved = validate_path("demo/../demo/Dockerfile")
    expected = os.path.realpath(allowed_base / "demo" / "Dockerfile")
    assert resolved == expected


def test_validate_path_rejects_illegal_characters(allowed_base):
    with pytest.raises(InvalidPathError, match="非法字符"):
        validate_path("demo/<bad>/Dockerfile")


def test_validate_path_rejects_missing_path(allowed_base):
    with pytest.raises(InvalidPathError, match="不存在"):
        validate_path("missing/Dockerfile")


def test_validate_path_rejects_path_outside_allowed_base(allowed_base, tmp_path):
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    outside_file = outside_dir / "Dockerfile"
    outside_file.write_text("FROM alpine", encoding="utf-8")

    with pytest.raises(InvalidPathError, match="必须在允许的目录下"):
        validate_path(str(outside_file))


def test_validate_path_accepts_relative_path(allowed_base):
    resolved = validate_path("demo/Dockerfile")
    expected = os.path.realpath(allowed_base / "demo" / "Dockerfile")
    assert resolved == expected


def test_validate_path_accepts_absolute_path(allowed_base):
    target = allowed_base / "demo" / "Dockerfile"
    resolved = validate_path(str(target))
    assert resolved == os.path.realpath(target)


def test_validate_path_rejects_unix_sensitive_directory(allowed_base, monkeypatch):
    monkeypatch.setattr("utils.path_validator.platform.system", lambda: "Linux")

    with pytest.raises(InvalidPathError, match="敏感目录"):
        validate_path("/etc/passwd")


def test_validate_path_hides_internal_details_in_production(allowed_base, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DEBUG", False)
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    (outside_dir / "Dockerfile").write_text("FROM alpine", encoding="utf-8")

    with pytest.raises(InvalidPathError, match="路径不在允许目录内或不可访问"):
        validate_path("../outside/Dockerfile")
