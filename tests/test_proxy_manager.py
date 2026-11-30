"""services/frp/proxy_manager 配置读写测试。"""
from unittest.mock import patch

from services.frp.exceptions import FRPConfigError
from services.frp.proxy_manager import (
    add_proxy_config,
    add_proxy_configs_batch,
    add_proxy_to_config,
    delete_container_proxy_configs,
    delete_proxy_config,
    find_proxy_section,
    remove_proxy_from_config,
    update_proxy_config,
)

_BASE = '''serverAddr = "127.0.0.1"
serverPort = 7000

'''

_EXISTING_PROXY = '''[[proxies]]
name = "my-container"
type = "tcp"
localIP = "127.0.0.1"
localPort = 8080
remotePort = 20001

'''

_SAMPLE_CONFIG = _BASE + _EXISTING_PROXY

_NEW_PROXY = {
    "name": "new-proxy",
    "type": "tcp",
    "localIP": "127.0.0.1",
    "localPort": 9000,
    "remotePort": 20002,
}


def test_remove_proxy_from_config_empty_name():
    assert remove_proxy_from_config(_SAMPLE_CONFIG, "") == _SAMPLE_CONFIG


def test_remove_proxy_from_config_removes_section():
    result = remove_proxy_from_config(_SAMPLE_CONFIG, "my-container")
    assert "my-container" not in result
    assert "serverAddr" in result


def _proxy_section(name, local_port=8080, remote_port=20001):
    return (
        f'[[proxies]]\n'
        f'name = "{name}"\n'
        f'type = "tcp"\n'
        f'localIP = "127.0.0.1"\n'
        f'localPort = {local_port}\n'
        f'remotePort = {remote_port}\n\n'
    )


def test_remove_proxy_from_config_unknown_name_unchanged():
    result = remove_proxy_from_config(_SAMPLE_CONFIG, "not-exist")
    assert result.strip() == _SAMPLE_CONFIG.strip()


def test_remove_proxy_from_config_does_not_remove_prefix_match():
    """缩短名称不应误删名称更长、前缀相同的代理段。"""
    config = _BASE + _proxy_section("web-svc") + _proxy_section("web", 3000, 20002)
    result = remove_proxy_from_config(config, "web")
    assert "web-svc" in result
    assert 'name = "web"\n' not in result


def test_remove_proxy_from_config_middle_proxy():
    config = (
        _BASE
        + _proxy_section("first", 8001, 20001)
        + _proxy_section("middle", 8002, 20002)
        + _proxy_section("last", 8003, 20003)
    )
    result = remove_proxy_from_config(config, "middle")
    assert "first" in result
    assert "last" in result
    assert "middle" not in result


def test_remove_proxy_from_config_special_chars_in_name():
    name = "ctf.chal-01_p"
    config = _BASE + _proxy_section(name)
    result = remove_proxy_from_config(config, name)
    assert name not in result
    assert "serverAddr" in result


def test_remove_proxy_from_config_collapses_excess_blank_lines():
    config = _BASE + _proxy_section("only-one") + "\n\n\n\n"
    result = remove_proxy_from_config(config, "only-one")
    assert "\n\n\n" not in result
    assert "serverAddr" in result


def test_remove_proxy_from_config_last_proxy_leaves_base():
    result = remove_proxy_from_config(_SAMPLE_CONFIG, "my-container")
    assert "[[proxies]]" not in result
    assert 'serverAddr = "127.0.0.1"' in result


def test_remove_proxy_from_config_multi_port_suffix():
    """删除主代理时不应连带删除多端口后缀代理。"""
    config = _BASE + _proxy_section("svc") + _proxy_section("svc-p-443-tcp", 8443, 20002)
    result = remove_proxy_from_config(config, "svc")
    assert 'name = "svc"\n' not in result
    assert "svc-p-443-tcp" in result


def test_find_proxy_section_missing_name():
    section, err = find_proxy_section(_SAMPLE_CONFIG, "")
    assert section is None
    assert err == "未提供代理名称"


def test_find_proxy_section_not_found():
    section, err = find_proxy_section(_SAMPLE_CONFIG, "missing")
    assert section is None
    assert "未找到" in err


def test_find_proxy_section_found():
    section, err = find_proxy_section(_SAMPLE_CONFIG, "my-container")
    assert err is None
    assert 'name = "my-container"' in section


def test_find_proxy_section_exact_name_among_prefixes():
    config = _BASE + _proxy_section("web-svc") + _proxy_section("web", 3000, 20002)
    section, err = find_proxy_section(config, "web")
    assert err is None
    assert 'name = "web"\n' in section
    assert "web-svc" not in section


def test_add_proxy_to_config_on_empty_base():
    result = add_proxy_to_config(_BASE, _NEW_PROXY)
    assert 'name = "new-proxy"' in result
    assert "[[proxies]]" in result


def test_add_proxy_to_config_replaces_existing():
    updated = dict(_NEW_PROXY)
    updated["name"] = "my-container"
    updated["localPort"] = 9090
    result = add_proxy_to_config(_SAMPLE_CONFIG, updated)
    assert result.count('name = "my-container"') == 1
    assert "localPort = 9090" in result


@patch("services.frp.proxy_manager.update_frp_config", return_value=(True, "ok"))
@patch("services.frp.proxy_manager.get_frp_config", return_value=_SAMPLE_CONFIG)
def test_add_proxy_config_success(mock_get, mock_update):
    ok, msg = add_proxy_config(_NEW_PROXY)
    assert ok is True
    assert msg == "ok"
    written = mock_update.call_args[0][0]
    assert 'name = "new-proxy"' in written


def test_add_proxy_config_missing_fields():
    ok, msg = add_proxy_config({"name": "only-name"})
    assert ok is False
    assert "localPort" in msg


@patch("services.frp.proxy_manager.normalize_proxy_config", side_effect=FRPConfigError("bad port", 400))
def test_add_proxy_config_normalize_error(_mock_norm):
    ok, msg = add_proxy_config({"name": "x", "localPort": 80})
    assert ok is False
    assert msg == "bad port"


@patch("services.frp.proxy_manager.update_frp_config", return_value=(True, "ok"))
@patch("services.frp.proxy_manager.get_frp_config", side_effect=FRPConfigError("missing file", 404))
@patch("services.frp.proxy_manager.get_common_config", return_value=_BASE)
def test_add_proxy_config_fallback_to_common(mock_common, mock_get, mock_update):
    ok, msg = add_proxy_config(_NEW_PROXY)
    assert ok is True
    mock_common.assert_called_once()


@patch("services.frp.proxy_manager.update_frp_config", return_value=(False, "write failed"))
@patch("services.frp.proxy_manager.get_frp_config", return_value=_BASE)
def test_add_proxy_config_update_failure(mock_get, mock_update):
    ok, msg = add_proxy_config(_NEW_PROXY)
    assert ok is False
    assert msg == "write failed"


@patch("services.frp.proxy_manager.add_proxy_to_config", return_value="no proxy name here")
@patch("services.frp.proxy_manager.get_frp_config", return_value=_BASE)
def test_add_proxy_config_not_in_written_config(mock_get, mock_add):
    ok, msg = add_proxy_config(_NEW_PROXY)
    assert ok is False
    assert "未找到" in msg


@patch("services.frp.proxy_manager.get_frp_config", side_effect=RuntimeError("boom"))
def test_add_proxy_config_unexpected_error(mock_get):
    ok, msg = add_proxy_config(_NEW_PROXY)
    assert ok is False
    assert "添加代理配置失败" in msg


def test_add_proxy_configs_batch_no_valid_entries():
    count, msg = add_proxy_configs_batch([{"name": "x"}, {"localPort": 80}])
    assert count == 0
    assert msg == "无有效代理配置"


@patch("services.frp.proxy_manager.update_frp_config", return_value=(True, "ok"))
@patch("services.frp.proxy_manager.get_frp_config", return_value=_BASE)
def test_add_proxy_configs_batch_success(mock_get, mock_update):
    count, msg = add_proxy_configs_batch([_NEW_PROXY, {"name": "p2", "localPort": 9100, "remotePort": 20003}])
    assert count == 2
    assert msg == "ok"


@patch("services.frp.proxy_manager.update_frp_config", return_value=(False, "disk full"))
@patch("services.frp.proxy_manager.get_frp_config", return_value=_BASE)
def test_add_proxy_configs_batch_write_failure(mock_get, mock_update):
    count, msg = add_proxy_configs_batch([_NEW_PROXY])
    assert count == 0
    assert msg == "disk full"


@patch("services.frp.proxy_manager.get_frp_config", side_effect=RuntimeError("boom"))
def test_add_proxy_configs_batch_exception(mock_get):
    count, msg = add_proxy_configs_batch([_NEW_PROXY])
    assert count == 0
    assert "批量添加" in msg


def test_update_proxy_config_empty_name():
    ok, msg = update_proxy_config("", _NEW_PROXY)
    assert ok is False
    assert "不能为空" in msg


@patch("services.frp.proxy_manager.update_frp_config", return_value=(True, "ok"))
@patch("services.frp.proxy_manager.get_frp_config", return_value=_SAMPLE_CONFIG)
def test_update_proxy_config_success(mock_get, mock_update):
    ok, msg = update_proxy_config("my-container", {"localPort": 8888, "remotePort": 20005})
    assert ok is True
    written = mock_update.call_args[0][0]
    assert "localPort = 8888" in written


@patch("services.frp.proxy_manager.get_frp_config", return_value=_BASE)
def test_update_proxy_config_not_found(mock_get):
    ok, msg = update_proxy_config("missing", {"localPort": 80})
    assert ok is False
    assert "未找到" in msg


@patch("services.frp.proxy_manager.get_frp_config", side_effect=RuntimeError("boom"))
def test_update_proxy_config_exception(mock_get):
    ok, msg = update_proxy_config("my-container", {"localPort": 80})
    assert ok is False
    assert "更新代理配置失败" in msg


@patch("services.frp.proxy_manager.update_frp_config", return_value=(True, "ok"))
@patch("services.frp.proxy_manager.get_frp_config", return_value=_SAMPLE_CONFIG)
def test_delete_proxy_config_success(mock_get, mock_update):
    ok, msg = delete_proxy_config("my-container")
    assert ok is True
    written = mock_update.call_args[0][0]
    assert "my-container" not in written


def test_delete_proxy_config_empty_name():
    ok, msg = delete_proxy_config("")
    assert ok is False


@patch("services.frp.proxy_manager.get_frp_config", return_value=_BASE)
def test_delete_proxy_config_not_found(mock_get):
    ok, msg = delete_proxy_config("missing")
    assert ok is False
    assert "未找到" in msg


@patch("services.frp.parser.list_proxies_from_content")
@patch("services.frp.proxy_manager.update_frp_config", return_value=(True, "ok"))
@patch("services.frp.proxy_manager.get_frp_config")
def test_delete_container_proxy_configs_removes_matching(mock_get, mock_update, mock_list):
    multi = _BASE + '''[[proxies]]
name = "web-svc"
type = "tcp"
localIP = "127.0.0.1"
localPort = 8080
remotePort = 20001

[[proxies]]
name = "web-svc-p-443-tcp"
type = "tcp"
localIP = "127.0.0.1"
localPort = 8443
remotePort = 20002

[[proxies]]
name = "other-svc"
type = "tcp"
localIP = "127.0.0.1"
localPort = 3000
remotePort = 20003

'''
    mock_get.return_value = multi
    mock_list.return_value = [
        {"name": "web-svc"},
        {"name": "web-svc-p-443-tcp"},
        {"name": "other-svc"},
    ]
    ok, msg = delete_container_proxy_configs("web-svc")
    assert ok is True
    written = mock_update.call_args[0][0]
    assert "web-svc" not in written
    assert "other-svc" in written


@patch("services.frp.parser.list_proxies_from_content")
@patch("services.frp.proxy_manager.get_frp_config", return_value=_SAMPLE_CONFIG)
def test_delete_container_proxy_configs_not_found(mock_get, mock_list):
    mock_list.return_value = [{"name": "my-container"}]
    ok, msg = delete_container_proxy_configs("unknown-container")
    assert ok is False
    assert "未找到容器" in msg


def test_delete_container_proxy_configs_empty_name():
    ok, msg = delete_container_proxy_configs("")
    assert ok is False
