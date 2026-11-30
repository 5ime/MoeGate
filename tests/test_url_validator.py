"""utils/url_validator Webhook SSRF 防护单测。"""
import socket
from unittest.mock import patch

import pytest

from utils.url_validator import mask_webhook_url, post_webhook_json, validate_webhook_url


def test_validate_webhook_url_allows_empty():
    ok, message = validate_webhook_url("")
    assert ok is True
    assert message == ""


def test_validate_webhook_url_rejects_non_http_scheme():
    ok, message = validate_webhook_url("ftp://example.com/hook")
    assert ok is False
    assert "http/https" in message


def test_validate_webhook_url_rejects_missing_hostname():
    ok, message = validate_webhook_url("https:///hook")
    assert ok is False
    assert "主机名" in message


def test_validate_webhook_url_rejects_embedded_credentials():
    ok, message = validate_webhook_url("https://user:pass@example.com/hook")
    assert ok is False
    assert "用户名或密码" in message


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/hook",
        "https://metadata.google.internal/hook",
        "http://127.0.0.1/hook",
        "http://10.0.0.1/hook",
        "http://192.168.1.10/hook",
        "http://169.254.169.254/latest/meta-data",
    ],
)
def test_validate_webhook_url_rejects_blocked_targets(url):
    ok, message = validate_webhook_url(url)
    assert ok is False
    assert message


def test_validate_webhook_url_allows_public_ip_literal():
    ok, message = validate_webhook_url("https://8.8.8.8/hook")
    assert ok is True
    assert message == ""


@patch("utils.url_validator.socket.getaddrinfo")
def test_validate_webhook_url_rejects_dns_rebinding(mock_getaddrinfo):
    mock_getaddrinfo.return_value = [
        (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("127.0.0.1", 443))
    ]

    ok, message = validate_webhook_url("https://public.example.com/hook")

    assert ok is False
    assert "解析到不允许的地址" in message
    mock_getaddrinfo.assert_called_once()


@patch("utils.url_validator.urllib3.HTTPConnectionPool")
@patch("utils.url_validator.socket.getaddrinfo")
def test_post_webhook_json_pins_single_dns_resolution(mock_getaddrinfo, mock_pool):
    mock_getaddrinfo.side_effect = [
        [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", 80))],
        [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("203.0.113.10", 80))],
    ]
    response = object()
    mock_pool.return_value.request.return_value = response

    result = post_webhook_json("http://example.com/hook", {"ok": True}, timeout=3)

    assert result is response
    mock_getaddrinfo.assert_called_once()
    mock_pool.assert_called_once_with("93.184.216.34", 80, timeout=3)
    mock_pool.return_value.request.assert_called_once()


@patch("utils.url_validator.socket.getaddrinfo")
def test_validate_webhook_url_allows_public_dns_resolution(mock_getaddrinfo):
    mock_getaddrinfo.return_value = [
        (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", 443))
    ]

    ok, message = validate_webhook_url("https://example.com/hook")

    assert ok is True
    assert message == ""


@patch("utils.url_validator.socket.getaddrinfo", side_effect=socket.gaierror("failed"))
def test_validate_webhook_url_rejects_unresolvable_host(_mock_getaddrinfo):
    ok, message = validate_webhook_url("https://missing.example.com/hook")
    assert ok is False
    assert "无法解析" in message


def test_mask_webhook_url_redacts_sensitive_parts():
    masked = mask_webhook_url("https://hooks.example.com/v1/secret-token-abcdef")
    assert masked.startswith("https://hooks.example.com")
    assert "/.../" in masked
    assert "abcdef" not in masked


def test_mask_webhook_url_returns_empty_for_blank_input():
    assert mask_webhook_url("") == ""
    assert mask_webhook_url("not-a-url") == ""
