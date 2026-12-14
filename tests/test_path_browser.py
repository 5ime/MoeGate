from pathlib import Path

from config import config
from utils import path_browser


def test_search_directories_matches_nested_name(tmp_path, monkeypatch):
    base = Path(tmp_path)
    (base / "alpha").mkdir()
    nested = base / "group" / "demo-app"
    nested.mkdir(parents=True)
    (nested / "Dockerfile").write_text("FROM alpine\n", encoding="utf-8")

    monkeypatch.setattr(config, "ALLOWED_BASE_DIR", str(base))

    result = path_browser.list_allowed_directories(query="demo")
    names = [item["name"] for item in result["directories"]]
    assert "demo-app" in names
    match = next(item for item in result["directories"] if item["name"] == "demo-app")
    assert match["deployable"] is True
    assert match["has_dockerfile"] is True
    assert match["has_children"] is False


def test_browse_crumbs_and_current_deployable(tmp_path, monkeypatch):
    base = Path(tmp_path)
    nested = base / "group" / "demo-app"
    nested.mkdir(parents=True)
    (nested / "Dockerfile").write_text("FROM alpine\n", encoding="utf-8")

    monkeypatch.setattr(config, "ALLOWED_BASE_DIR", str(base))

    root = path_browser.list_allowed_directories()
    assert root["relative_path"] == ""
    assert root["crumbs"] == [{"name": "根目录", "relative_path": ""}]
    assert root["deployable"] is False
    group = next(item for item in root["directories"] if item["name"] == "group")
    assert group["has_children"] is True

    leaf = path_browser.list_allowed_directories("group/demo-app")
    assert leaf["deployable"] is True
    assert leaf["has_dockerfile"] is True
    assert leaf["has_children"] is False
    assert leaf["directories"] == []
    assert [c["name"] for c in leaf["crumbs"]] == ["根目录", "group", "demo-app"]
