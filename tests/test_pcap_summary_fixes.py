"""pcap 摘要解析回归：IPv6 扩展头、busybox Wget 识别。"""
import struct

from utils import pcap_summary


def _pcap(path, frames, magic=b"\xd4\xc3\xb2\xa1", scale=1_000_000):
    header = magic + struct.pack("<HHiIII", 2, 4, 0, 0, 65535, 1)
    blocks = []
    for index, frame in enumerate(frames):
        blocks.append(struct.pack("<IIII", 1000, index * 1000, len(frame), len(frame)))
        blocks.append(frame)
    path.write_bytes(header + b"".join(blocks))


def _http(method: str, target: str, ua: str) -> bytes:
    return (
        f"{method} {target} HTTP/1.1\r\n"
        f"Host: target.local\r\n"
        f"User-Agent: {ua}\r\n"
        "\r\n"
    ).encode()


def _ethernet_ipv6_tcp(payload: bytes, next_header: int = 6, ext: bool = False, seq: int = 1, flags: int = 0x18) -> bytes:
    tcp = struct.pack("!HHIIBBHHH", 40000, 80, seq, 1, 0x50, flags, 8192, 0, 0)
    src = bytes.fromhex("fd000000000000000000000000000001")
    dst = bytes.fromhex("fd000000000000000000000000000002")
    tcp_part = tcp + payload
    if ext:
        # IPv6 逐跳选项头（8 字节）：next=TCP, hdr_ext_len=0
        hop_by_hop = bytes([6, 0, 0, 0, 0, 0, 0, 0])
        next_header = 0
        body = hop_by_hop + tcp_part
    else:
        body = tcp_part
    ipv6 = struct.pack("!IHBB", 6 << 28, len(body), next_header, 64) + src + dst + body
    eth = b"\xaa" * 6 + b"\xbb" * 6 + struct.pack("!H", 0x86DD)
    return eth + ipv6


def test_ipv6_with_hop_by_hop_header_is_parsed(tmp_path):
    """带扩展头的 IPv6 TCP 不能被当成非 TCP 丢掉（否则整段 HTTPS/HTTP 证据缺失）。"""
    path = tmp_path / "traffic-1.pcap0"
    _pcap(path, [_ethernet_ipv6_tcp(_http("GET", "/v6.php", "curl/8.0"), ext=True)])

    summary = pcap_summary.summarize_files([path])

    assert summary["packets"] == 1
    assert [item["path"] for item in summary["http_requests"]] == ["/v6.php"]
    assert summary["flows"], "IPv6 TCP 流应被统计"


def test_ipv6_without_extension_header_still_works(tmp_path):
    path = tmp_path / "traffic-2.pcap0"
    _pcap(path, [_ethernet_ipv6_tcp(_http("GET", "/plain.php", "curl/8.0"))])

    summary = pcap_summary.summarize_files([path])

    assert summary["http_requests"][0]["path"] == "/plain.php"


def test_busybox_wget_is_flagged_as_automation(tmp_path):
    """busybox 的 UA 是裸 `Wget`（没有斜杠），旧正则会漏掉这类机器请求。"""
    path = tmp_path / "traffic-3.pcap0"
    _pcap(path, [_ethernet_ipv6_tcp(_http("GET", "/", "Wget"))])

    summary = pcap_summary.summarize_files([path])

    assert "Wget" in summary["signals"]["automation_user_agents"]
    assert summary["signals"]["automation_clients"] == ["fd00:0:0:0:0:0:0:1"]


def test_nanosecond_pcap_magic_is_supported(tmp_path):
    path = tmp_path / "traffic-4.pcap0"
    _pcap(
        path,
        [_ethernet_ipv6_tcp(_http("GET", "/nsec.php", "curl/8.0"))],
        magic=b"\x4d\x3c\xb2\xa1",
    )

    summary = pcap_summary.summarize_files([path])

    assert summary["packets"] == 1
    assert summary["first_seen"] is not None


def test_split_request_across_segments_is_reassembled(tmp_path):
    """请求行/请求头被 TCP 分段时，必须按流重组，不能整条丢掉。"""
    request = _http("GET", "/split/path.php?id=1", "python-requests/2.31.0")
    cut = len(request) // 2
    path = tmp_path / "traffic-split.pcap0"
    _pcap(
        path,
        [
            _ethernet_ipv6_tcp(request[:cut], seq=1),
            _ethernet_ipv6_tcp(request[cut:], seq=1 + cut),
        ],
    )

    summary = pcap_summary.summarize_files([path])

    assert len(summary["http_requests"]) == 1
    item = summary["http_requests"][0]
    assert item["path"] == "/split/path.php?id=1"
    assert item["host"] == "target.local"
    assert item["user_agent"] == "python-requests/2.31.0"


def test_split_header_keeps_user_agent(tmp_path):
    request = _http("GET", "/ua.php", "sqlmap/1.7.2#stable")
    cut = request.index(b"User-Agent") + 5
    path = tmp_path / "traffic-header-split.pcap0"
    _pcap(
        path,
        [
            _ethernet_ipv6_tcp(request[:cut], seq=100),
            _ethernet_ipv6_tcp(request[cut:], seq=100 + cut),
        ],
    )

    summary = pcap_summary.summarize_files([path])

    assert summary["http_requests"][0]["user_agent"] == "sqlmap/1.7.2#stable"


def test_retransmission_is_not_double_counted(tmp_path):
    request = _http("GET", "/retrans.php", "curl/8.0")
    path = tmp_path / "traffic-retrans.pcap0"
    _pcap(
        path,
        [
            _ethernet_ipv6_tcp(request, seq=1),
            _ethernet_ipv6_tcp(request, seq=1),
        ],
    )

    summary = pcap_summary.summarize_files([path])

    assert len(summary["http_requests"]) == 1


def test_pipelined_requests_in_one_segment_are_counted(tmp_path):
    payload = _http("GET", "/one.php", "curl/8.0") + _http("GET", "/two.php", "curl/8.0")
    path = tmp_path / "traffic-pipeline.pcap0"
    _pcap(path, [_ethernet_ipv6_tcp(payload, seq=1)])

    summary = pcap_summary.summarize_files([path])

    assert [item["path"] for item in summary["http_requests"]] == ["/one.php", "/two.php"]


def test_post_body_that_looks_like_a_request_is_not_counted(tmp_path):
    body = b"GET /fake.php HTTP/1.1\r\n\r\n"
    head = (
        "POST /upload.php HTTP/1.1\r\n"
        "Host: target.local\r\n"
        "User-Agent: curl/8.0\r\n"
        f"Content-Length: {len(body)}\r\n"
        "\r\n"
    ).encode()
    request = head + body
    path = tmp_path / "traffic-body.pcap0"
    # 头部一段、主体一段：body 里故意包含完整的 GET 请求行
    _pcap(
        path,
        [
            _ethernet_ipv6_tcp(request[:len(head)], seq=1),
            _ethernet_ipv6_tcp(request[len(head):], seq=1 + len(head)),
        ],
    )

    summary = pcap_summary.summarize_files([path])

    assert [item["path"] for item in summary["http_requests"]] == ["/upload.php"]


def test_syn_resets_reassembly_for_reused_four_tuple(tmp_path):
    """同一四元组被新连接复用时，ISN 会跳回小值；SYN 必须清掉旧的半条请求。"""
    first = _http("GET", "/first.php", "curl/8.0")
    second = _http("GET", "/second.php", "curl/8.0")
    path = tmp_path / "traffic-reuse.pcap0"
    _pcap(
        path,
        [
            _ethernet_ipv6_tcp(first, seq=1000),
            # SYN：新连接，序号重新开始
            _ethernet_ipv6_tcp(b"", seq=1, flags=0x02),
            _ethernet_ipv6_tcp(second, seq=2),
        ],
    )

    summary = pcap_summary.summarize_files([path])

    assert [item["path"] for item in summary["http_requests"]] == ["/first.php", "/second.php"]
