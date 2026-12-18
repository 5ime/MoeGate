"""连接摘要字段：端口 / FRP / 到期时间的稳定形状。"""

from services.container.connection_summary import (
    attach_connection_summary,
    build_connection_summary,
    build_frp_access_url,
)


class _Cfg:
    FRP_SERVER_ADDR = "frp.example.com"
    FRP_VHOST_HTTP_PORT = 8080


def test_normalize_ports_and_sort():
    summary = build_connection_summary(
        {
            "ports": {"443/tcp": "30001", "80/tcp": "30000", "53/udp": "30002"},
            "container_id": "abc",
        },
        app_config=_Cfg(),
    )
    assert summary["ports"] == [
        {"container_port": "443", "host_port": 30001, "protocol": "tcp"},
        {"container_port": "80", "host_port": 30000, "protocol": "tcp"},
        {"container_port": "53", "host_port": 30002, "protocol": "udp"},
    ]
    assert summary["frp"] == []
    assert summary["expires_at"] is None


def test_frp_http_and_tcp_access_urls():
    cfg = _Cfg()
    http_url = build_frp_access_url(
        {"type": "http", "customDomains": ["web.ctf.example"], "remotePort": 80},
        cfg,
    )
    assert http_url == "http://web.ctf.example:8080"

    tcp_url = build_frp_access_url(
        {"type": "tcp", "remotePort": 2333},
        cfg,
    )
    assert tcp_url == "frp.example.com:2333"


def test_attach_connection_with_frp_and_expires(monkeypatch):
    class _Manager:
        def get_expires_at(self, container_id):
            assert container_id == "cid-1"
            return 1733000000

    monkeypatch.setattr(
        "utils.container_manager.get_container_manager",
        lambda: _Manager(),
    )

    info = {
        "container_id": "cid-1",
        "ports": {"80/tcp": "20000"},
        "compose_service": "web",
        "compose_project_id": "proj-1",
        "frp_proxy_configs": [
            {
                "name": "cid-1-p-80",
                "type": "tcp",
                "remotePort": 40000,
                "customDomains": [],
            }
        ],
    }
    attach_connection_summary(info, app_config=_Cfg())
    conn = info["connection"]
    assert conn["expires_at"] == 1733000000
    assert conn["compose_service"] == "web"
    assert conn["compose_project_id"] == "proj-1"
    assert conn["frp"][0]["access"] == "frp.example.com:40000"
    assert conn["frp"][0]["remote_port"] == 40000
