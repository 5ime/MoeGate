"""services/frp/config_document 结构化读写测试。"""
import tomllib

from services.frp.config_document import (
    find_proxy_in_document,
    load_config_document,
    remove_proxy_from_document,
    serialize_config_document,
    upsert_proxy_in_document,
    validate_and_fix_document,
)

_BASE = '''serverAddr = "127.0.0.1"
serverPort = 7000

[auth]
method = "token"
token = "secret"

'''

_PROXY_A = """[[proxies]]
name = "web-svc"
type = "tcp"
localIP = "127.0.0.1"
localPort = 8080
remotePort = 20001

"""

_PROXY_B = """[[proxies]]
name = "web"
type = "tcp"
localIP = "127.0.0.1"
localPort = 3000
remotePort = 20002

"""


def test_load_and_serialize_round_trip():
    original = _BASE + _PROXY_A + _PROXY_B
    data = load_config_document(original)
    assert data["serverAddr"] == "127.0.0.1"
    assert len(data["proxies"]) == 2
    restored = serialize_config_document(data)
    reparsed = load_config_document(restored)
    assert reparsed["serverAddr"] == "127.0.0.1"
    names = [p["name"] for p in reparsed["proxies"]]
    assert names == ["web-svc", "web"]


def test_remove_proxy_from_document_exact_match():
    data = load_config_document(_BASE + _PROXY_A + _PROXY_B)
    data = remove_proxy_from_document(data, "web")
    names = [p["name"] for p in data["proxies"]]
    assert names == ["web-svc"]


def test_upsert_proxy_replaces_existing():
    data = load_config_document(_BASE + _PROXY_A)
    data = upsert_proxy_in_document(
        data,
        {
            "name": "web-svc",
            "type": "tcp",
            "localIP": "127.0.0.1",
            "localPort": 9090,
            "remotePort": 20005,
        },
    )
    entry = find_proxy_in_document(data, "web-svc")
    assert entry["localPort"] == 9090


def test_validate_and_fix_document_drops_invalid_http():
    config = _BASE + """[[proxies]]
name = "bad-http"
type = "http"
localIP = "127.0.0.1"
localPort = 8080

"""
    data = validate_and_fix_document(load_config_document(config))
    assert data.get("proxies") == []


def test_serialize_produces_valid_toml():
    data = load_config_document(_BASE + _PROXY_A)
    text = serialize_config_document(data)
    parsed = tomllib.loads(text)
    assert parsed["proxies"][0]["name"] == "web-svc"
