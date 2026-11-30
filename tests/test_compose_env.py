"""Compose 环境变量解析：单容器单 FLAG / 多容器多 FLAG 槽位 / 多容器共享 FLAG。"""
from services.container.compose_env import (
    apply_compose_service_env,
    resolve_compose_service_env,
)


def test_resolve_only_injects_referenced_global_vars():
    service = {"environment": ["DEDECMS_FLAG=${DEDECMS_FLAG}"]}
    global_env = {
        "DEDECMS_FLAG": "flag{dede}",
        "XINHU_FLAG": "flag{xinhu}",
        "Redis_FLAG": "flag{redis}",
        "Struts2_FLAG": "flag{struts}",
    }

    resolved = resolve_compose_service_env(service, global_env, multi_service=True)

    assert resolved == {"DEDECMS_FLAG": "flag{dede}"}
    assert "XINHU_FLAG" not in resolved
    assert "Redis_FLAG" not in resolved
    assert "Struts2_FLAG" not in resolved


def test_resolve_command_only_flag_does_not_leak_siblings():
    service = {
        "command": ["/bin/sh", "-c", "echo '${Redis_FLAG}' > /flag && redis-server"],
    }
    global_env = {
        "DEDECMS_FLAG": "flag{dede}",
        "Redis_FLAG": "flag{redis}",
        "Struts2_FLAG": "flag{struts}",
    }

    resolved = resolve_compose_service_env(service, global_env, multi_service=True)

    assert resolved == {"Redis_FLAG": "flag{redis}"}


def test_apply_compose_service_env_isolates_flags_across_services():
    global_env = {
        "DEDECMS_FLAG": "flag{dede}",
        "XINHU_FLAG": "flag{xinhu}",
        "Redis_FLAG": "flag{redis}",
        "Struts2_FLAG": "flag{struts}",
    }
    dedecms = {"environment": ["DEDECMS_FLAG=${DEDECMS_FLAG}"]}
    xinhu = {"environment": ["XINHU_FLAG=${XINHU_FLAG}"]}
    redis = {
        "command": ["/bin/sh", "-c", "echo '${Redis_FLAG}' > /flag && docker-entrypoint.sh redis-server"],
    }
    struts = {
        "command": ["/bin/sh", "-c", "echo '${Struts2_FLAG}' > /flag && catalina.sh run"],
    }

    apply_compose_service_env(dedecms, global_env, multi_service=True, service_name="moectf_dedecms")
    apply_compose_service_env(xinhu, global_env, multi_service=True, service_name="moectf_xinhu")
    apply_compose_service_env(redis, global_env, multi_service=True, service_name="vulhub_redis")
    apply_compose_service_env(struts, global_env, multi_service=True, service_name="vulhub_struts2")

    assert dedecms["environment"] == {"DEDECMS_FLAG": "flag{dede}"}
    assert xinhu["environment"] == {"XINHU_FLAG": "flag{xinhu}"}
    assert redis["environment"] == {"Redis_FLAG": "flag{redis}"}
    assert redis["command"] == [
        "/bin/sh",
        "-c",
        "echo 'flag{redis}' > /flag && docker-entrypoint.sh redis-server",
    ]
    assert struts["environment"] == {"Struts2_FLAG": "flag{struts}"}
    assert struts["command"] == [
        "/bin/sh",
        "-c",
        "echo 'flag{struts}' > /flag && catalina.sh run",
    ]


def test_single_service_injects_full_env_without_placeholder():
    """模式 1：单 service 完整透传，compose 未声明的变量也进入容器。"""
    service = {"build": "../", "environment": {"OTHER": "1"}}

    resolved = resolve_compose_service_env(
        service, {"FLAG": "flag{single}", "EXTRA": "x"}, multi_service=False
    )

    assert resolved == {"OTHER": "1", "FLAG": "flag{single}", "EXTRA": "x"}


def test_shared_flag_replaces_command_placeholder():
    """模式 3：command 里的 ${FLAG} 同样被替换成下发值。"""
    redis = {"command": ["/bin/sh", "-c", "echo '${FLAG}' > /flag && redis-server"]}

    apply_compose_service_env(redis, {"FLAG": "flag{shared}"}, multi_service=True, service_name="redis")

    assert redis["command"][2] == "echo 'flag{shared}' > /flag && redis-server"
    assert redis["environment"]["FLAG"] == "flag{shared}"


def test_empty_flag_value_is_treated_as_missing():
    """空值/空白 FLAG 视为未下发，不覆盖容器，回退为随机 flag。"""
    web = {"environment": ["FLAG=${FLAG}"]}

    apply_compose_service_env(web, {"FLAG": "   "}, multi_service=True, service_name="web")

    assert web["environment"]["FLAG"].startswith("flag{")
    assert web["environment"]["FLAG"] != "flag{   }"


def test_multi_service_shared_flag_is_default():
    """模式 3（默认）：下发的 FLAG 注入所有 service，多容器共用同一个值。"""
    global_env = {"FLAG": "flag{from-platform}"}
    web = {"environment": ["FLAG=${FLAG}"]}
    opsagent = {"environment": ["FLAG=${FLAG}"]}

    apply_compose_service_env(web, global_env, multi_service=True, service_name="web")
    apply_compose_service_env(opsagent, global_env, multi_service=True, service_name="opsagent")

    assert web["environment"]["FLAG"] == "flag{from-platform}"
    assert opsagent["environment"]["FLAG"] == "flag{from-platform}"


def test_shared_flag_reaches_services_without_reference():
    """共享模式下所有容器都拿到 FLAG，不要求 compose 里逐个声明 ${FLAG}。"""
    global_env = {"FLAG": "flag{from-platform}"}
    web = {"environment": {"STATIC": "1"}}
    hardcoded = {"environment": {"FLAG": "flag{placeholder-in-compose}"}}

    apply_compose_service_env(web, global_env, multi_service=True, service_name="web")
    apply_compose_service_env(hardcoded, global_env, multi_service=True, service_name="hardcoded")

    assert web["environment"]["STATIC"] == "1"
    assert web["environment"]["FLAG"] == "flag{from-platform}"
    # 下发值优先于 compose 里写死的占位 flag
    assert hardcoded["environment"]["FLAG"] == "flag{from-platform}"


def test_shared_flag_generates_random_when_not_provided():
    """未下发 FLAG 时，引用 ${FLAG} 的 service 各自生成随机值（平台无法校验，仅本地可用）。"""
    web = {"environment": ["FLAG=${FLAG}"]}
    db = {"environment": ["FLAG=${FLAG}"]}

    apply_compose_service_env(web, {}, multi_service=True, service_name="web")
    apply_compose_service_env(db, {}, multi_service=True, service_name="db")

    assert web["environment"]["FLAG"].startswith("flag{")
    assert db["environment"]["FLAG"].startswith("flag{")
    assert web["environment"]["FLAG"] != db["environment"]["FLAG"]


def test_custom_flag_slots_are_isolated():
    """模式 2：自定义槽位按名字透传，未引用的槽位不会泄漏。"""
    global_env = {"FLAG": "flag{shared}", "DEDECMS_FLAG": "flag{dede}", "XINHU_FLAG": "flag{xinhu}"}
    dedecms = {"environment": ["DEDECMS_FLAG=${DEDECMS_FLAG}"]}

    resolved = resolve_compose_service_env(dedecms, global_env, multi_service=True)

    # 共享槽位 FLAG 与自定义槽位可以同时存在，互不影响
    assert resolved == {"DEDECMS_FLAG": "flag{dede}", "FLAG": "flag{shared}"}
