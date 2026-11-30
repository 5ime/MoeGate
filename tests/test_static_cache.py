"""静态资源缓存与预压缩选择。"""

import gzip
import os

from flask import Flask

from utils.static_cache import (
    IMMUTABLE_CACHE,
    NO_CACHE,
    cache_control_for,
    is_hashed_asset,
    send_static,
)


def test_hashed_assets_are_detected():
    assert is_hashed_asset("assets/index-BL827GWP.js")
    assert is_hashed_asset("assets/SystemTab-CkgUbQiD.js")
    assert not is_hashed_asset("index.html")
    assert not is_hashed_asset("assets/logo.svg")


def test_cache_control_by_path():
    assert cache_control_for("assets/index-BL827GWP.js") == IMMUTABLE_CACHE
    assert cache_control_for("index.html") == NO_CACHE
    assert cache_control_for("favicon.ico") == NO_CACHE


def _make_app(static_dir):
    app = Flask(__name__)
    return app


def test_serves_brotli_when_accepted(tmp_path):
    payload = b"console.log('hello');" * 100
    target = tmp_path / "assets"
    target.mkdir()
    (target / "app-abc123.js").write_bytes(payload)
    (target / "app-abc123.js.br").write_bytes(b"brotli-bytes")
    (target / "app-abc123.js.gz").write_bytes(gzip.compress(payload))

    app = _make_app(tmp_path)
    with app.test_request_context("/static/assets/app-abc123.js", headers={"Accept-Encoding": "gzip, br"}):
        response = send_static(str(tmp_path), "assets/app-abc123.js")
        assert response.headers["Content-Encoding"] == "br"
        assert "javascript" in response.headers["Content-Type"]
        assert response.headers["Cache-Control"] == IMMUTABLE_CACHE
        assert response.get_data() == b"brotli-bytes"


def test_falls_back_to_gzip_when_brotli_absent(tmp_path):
    payload = b"body{color:red}" * 50
    compressed = gzip.compress(payload)
    target = tmp_path / "assets"
    target.mkdir()
    (target / "app-def456.css").write_bytes(payload)
    (target / "app-def456.css.gz").write_bytes(compressed)

    app = _make_app(tmp_path)
    with app.test_request_context("/static/assets/app-def456.css", headers={"Accept-Encoding": "gzip"}):
        response = send_static(str(tmp_path), "assets/app-def456.css")
        assert response.headers["Content-Encoding"] == "gzip"
        assert response.get_data() == compressed


def test_plain_response_when_no_precompressed_copy(tmp_path):
    (tmp_path / "index.html").write_text("<div>hi</div>", encoding="utf-8")

    app = _make_app(tmp_path)
    with app.test_request_context("/", headers={"Accept-Encoding": "br"}):
        response = send_static(str(tmp_path), "index.html")
        assert "Content-Encoding" not in response.headers
        assert response.headers["Cache-Control"] == NO_CACHE


def test_precompressed_files_are_ignored_for_unknown_extension(tmp_path):
    (tmp_path / "note.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "note.txt.br").write_bytes(b"compressed")

    app = _make_app(tmp_path)
    with app.test_request_context("/note.txt", headers={"Accept-Encoding": "br"}):
        response = send_static(str(tmp_path), "note.txt")
        assert "Content-Encoding" not in response.headers
        response.direct_passthrough = False
        assert os.fsdecode(response.get_data()) == "hello"
