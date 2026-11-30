from pathlib import Path

from utils import path_browser


def test_search_directories_matches_nested_name(tmp_path, monkeypatch):
    base = Path(tmp_path)
    (base / "alpha").mkdir()
    nested = base / "group" / "demo-app"
    nested.mkdir(parents=True)
    (nested / "Dockerfile").write_text("FROM alpine\n", encoding="utf-8")

    class _Cfg:
        ALLOWED_BASE_DIR = str(base)

    monkeypatch.setattr(path_browser, "config", _Cfg())

    result = path_browser.list_allowed_directories(query="demo")
    names = [item["name"] for item in result["directories"]]
    assert "demo-app" in names
    match = next(item for item in result["directories"] if item["name"] == "demo-app")
    assert match["deployable"] is True
    assert match["has_dockerfile"] is True
