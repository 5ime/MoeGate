"""系统设置相关辅助函数。"""

import ipaddress
import re
from typing import Dict, List, Optional, Tuple

from config import config
from config.settings import parse_ip_networks
from services import runtime_store
from utils.ops_settings import _parse_bool
from utils.runtime_config import (
    validate_runtime_compose_subnet,
    validate_runtime_max_containers,
    validate_runtime_quota_ceiling,
)


def build_image_source_setting_data(
    *,
    image_source: Optional[str] = None,
    allow_build_image_reuse: Optional[bool] = None,
) -> Dict[str, object]:
    return {
        "image_source": image_source if image_source is not None else (config.IMAGE_SOURCE or ""),
        "allow_build_image_reuse": (
            bool(getattr(config, "ALLOW_BUILD_IMAGE_REUSE", True))
            if allow_build_image_reuse is None
            else bool(allow_build_image_reuse)
        ),
    }


def parse_image_source_update(body: Dict[str, object]) -> Tuple[Optional[str], Optional[Dict[str, object]]]:
    if not isinstance(body, dict) or not body:
        return "没有可更新的字段", None

    values: Dict[str, object] = {}

    if "image_source" in body:
        image_source_raw = body.get("image_source")
        if not isinstance(image_source_raw, str):
            return "字段 image_source 必须为字符串", None
        values["image_source"] = image_source_raw.strip()

    if "allow_build_image_reuse" in body:
        err, value = _parse_bool(body.get("allow_build_image_reuse"), field="allow_build_image_reuse")
        if err:
            return err, None
        values["allow_build_image_reuse"] = value

    if not values:
        return "没有可更新的字段", None
    return None, values


def build_webui_settings_data(
    *,
    api_base: Optional[str] = None,
    poll_interval_sec: Optional[int] = None,
    max_containers: Optional[int] = None,
    max_renew_times: Optional[int] = None,
) -> Dict[str, object]:
    return {
        "api_base": (config.WEBUI_API_BASE or "").strip() if api_base is None else api_base,
        "poll_interval_sec": int(config.WEBUI_POLL_INTERVAL_SEC or 30) if poll_interval_sec is None else poll_interval_sec,
        "max_containers": int(config.MAX_CONTAINERS or 30) if max_containers is None else max_containers,
        "max_renew_times": int(config.MAX_RENEW_TIMES or 3) if max_renew_times is None else max_renew_times,
    }


def build_container_defaults_data() -> Dict[str, object]:
    return {
        "max_time": int(config.MAX_TIME or 3600),
        "min_port": int(config.MIN_PORT or 20000),
        "max_port": int(config.MAX_PORT or 30000),
        "memory_limit": str(config.CONTAINER_MEMORY_LIMIT or "512m"),
        "cpu_limit": None if config.CONTAINER_CPU_LIMIT is None else float(config.CONTAINER_CPU_LIMIT),
        "cpu_shares": int(config.CONTAINER_CPU_SHARES or 1024),
    }


# 与 config.__post_init__ 的启动校验保持一致：运行态改坏了一样会让后续创建失败，
# 所以先在接口层挡住，避免把非法值写进 runtime_settings.json 拖垮下次启动。
_MEMORY_LIMIT_RE = re.compile(r"^\d+(?:\.\d+)?\s*[bkmg]b?$", re.IGNORECASE)
_MAX_TIME_LIMIT = 86400 * 7
_CONTAINER_DEFAULT_FIELDS = {
    "max_time": "MAX_TIME",
    "min_port": "MIN_PORT",
    "max_port": "MAX_PORT",
    "memory_limit": "CONTAINER_MEMORY_LIMIT",
    "cpu_limit": "CONTAINER_CPU_LIMIT",
    "cpu_shares": "CONTAINER_CPU_SHARES",
}


def parse_container_defaults_update(
    body: Dict[str, object],
) -> Tuple[Optional[str], Optional[Dict[str, object]]]:
    values: Dict[str, object] = {}

    for key in ("max_time", "min_port", "max_port", "cpu_shares"):
        if key not in body:
            continue
        raw = body[key]
        if isinstance(raw, bool) or not isinstance(raw, (int, str)):
            return f"字段 {key} 必须为整数", None
        try:
            values[key] = int(raw)
        except (TypeError, ValueError):
            return f"字段 {key} 必须为整数", None

    if "memory_limit" in body:
        raw = body["memory_limit"]
        text = raw.strip() if isinstance(raw, str) else ""
        if not _MEMORY_LIMIT_RE.match(text):
            return "字段 memory_limit 格式非法，示例: 512m / 2g / 1048576", None
        values["memory_limit"] = text

    if "cpu_limit" in body:
        raw = body["cpu_limit"]
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            values["cpu_limit"] = None
        else:
            try:
                cpu_limit = float(raw)
            except (TypeError, ValueError):
                return "字段 cpu_limit 必须为数字，留空表示不限制", None
            if cpu_limit <= 0:
                return "字段 cpu_limit 必须大于 0", None
            values["cpu_limit"] = cpu_limit

    if not values:
        return "没有可更新的字段", None

    max_time = int(values.get("max_time", config.MAX_TIME or 3600))
    if max_time <= 0 or max_time > _MAX_TIME_LIMIT:
        return f"字段 max_time 必须在 1 到 {_MAX_TIME_LIMIT} 秒之间", None

    min_port = int(values.get("min_port", config.MIN_PORT))
    max_port = int(values.get("max_port", config.MAX_PORT))
    if min_port < 1024:
        return "字段 min_port 不能小于 1024（系统保留端口）", None
    if max_port > 65535:
        return "字段 max_port 不能超过 65535", None
    if min_port >= max_port:
        return "字段 min_port 必须小于 max_port", None

    cpu_shares = values.get("cpu_shares", config.CONTAINER_CPU_SHARES)
    if cpu_shares is not None and int(cpu_shares) < 0:
        return "字段 cpu_shares 不能为负数", None

    return None, values


def apply_container_defaults_update(values: Dict[str, object]) -> None:
    updates = {
        field_name: values[key]
        for key, field_name in _CONTAINER_DEFAULT_FIELDS.items()
        if key in values
    }
    runtime_store.set_many(updates)


def build_networking_settings_data(
    *,
    compose_managed_subnet_pool: Optional[str] = None,
    compose_managed_subnet_prefix: Optional[int] = None,
) -> Dict[str, object]:
    return {
        "compose_managed_subnet_pool": (
            str(getattr(config, "COMPOSE_MANAGED_SUBNET_POOL", "172.30.0.0/16") or "172.30.0.0/16")
            if compose_managed_subnet_pool is None
            else compose_managed_subnet_pool
        ),
        "compose_managed_subnet_prefix": (
            int(getattr(config, "COMPOSE_MANAGED_SUBNET_PREFIX", 24) or 24)
            if compose_managed_subnet_prefix is None
            else compose_managed_subnet_prefix
        ),
    }


def parse_webui_settings_update(body: Dict[str, object]) -> Tuple[Optional[str], Optional[Dict[str, object]]]:
    api_base_raw = body.get("api_base")
    poll_interval_sec_raw = body.get("poll_interval_sec")
    update_max_containers = "max_containers" in body
    update_max_renew_times = "max_renew_times" in body

    if not isinstance(api_base_raw, str):
        return "字段 api_base 必须为字符串", None

    try:
        poll_interval_sec = int(poll_interval_sec_raw)
    except (TypeError, ValueError):
        return "字段 poll_interval_sec 必须为正整数", None

    if poll_interval_sec <= 0:
        return "字段 poll_interval_sec 必须为正整数", None

    values: Dict[str, object] = {
        "api_base": api_base_raw.strip(),
        "poll_interval_sec": poll_interval_sec,
    }

    if update_max_containers:
        try:
            max_containers = int(body["max_containers"])
        except (TypeError, ValueError):
            return "字段 max_containers 必须为正整数", None
        if max_containers <= 0:
            return "字段 max_containers 必须为正整数", None

        max_containers_err = validate_runtime_max_containers(max_containers)
        if max_containers_err:
            return max_containers_err, None

        quota_err = validate_runtime_quota_ceiling("max_containers", max_containers, "MAX_CONTAINERS")
        if quota_err:
            return quota_err, None

        values["max_containers"] = max_containers

    if update_max_renew_times:
        try:
            max_renew_times = int(body["max_renew_times"])
        except (TypeError, ValueError):
            return "字段 max_renew_times 必须为非负整数", None
        if max_renew_times < 0:
            return "字段 max_renew_times 必须为非负整数", None

        renew_err = validate_runtime_quota_ceiling("max_renew_times", max_renew_times, "MAX_RENEW_TIMES")
        if renew_err:
            return renew_err, None

        values["max_renew_times"] = max_renew_times

    return None, values


def apply_webui_settings_update(values: Dict[str, object]) -> None:
    updates: Dict[str, object] = {
        "WEBUI_API_BASE": values["api_base"] or None,
        "WEBUI_POLL_INTERVAL_SEC": int(values["poll_interval_sec"]),
    }
    if "max_containers" in values:
        updates["MAX_CONTAINERS"] = int(values["max_containers"])
    if "max_renew_times" in values:
        updates["MAX_RENEW_TIMES"] = int(values["max_renew_times"])
    runtime_store.set_many(updates)


def parse_networking_settings_update(body: Dict[str, object]) -> Tuple[Optional[str], Optional[Dict[str, object]]]:
    subnet_pool_raw = body.get("compose_managed_subnet_pool")
    subnet_prefix_raw = body.get("compose_managed_subnet_prefix")

    if not isinstance(subnet_pool_raw, str):
        return "字段 compose_managed_subnet_pool 必须为字符串", None

    try:
        subnet_prefix = int(subnet_prefix_raw)
    except (TypeError, ValueError):
        return "字段 compose_managed_subnet_prefix 必须为整数", None

    normalized_pool, subnet_err = validate_runtime_compose_subnet(subnet_pool_raw, subnet_prefix)
    if subnet_err:
        return subnet_err, None

    return None, {
        "compose_managed_subnet_pool": normalized_pool,
        "compose_managed_subnet_prefix": subnet_prefix,
    }


def apply_networking_settings_update(values: Dict[str, object]) -> None:
    runtime_store.set_many({
        "COMPOSE_MANAGED_SUBNET_POOL": str(values["compose_managed_subnet_pool"]),
        "COMPOSE_MANAGED_SUBNET_PREFIX": int(values["compose_managed_subnet_prefix"]),
    })


def parse_access_control_update(
    body: Dict[str, object],
    *,
    current_client_ip: str,
    require_caller_in_list: bool = True,
) -> Tuple[Optional[str], Optional[Dict[str, object]]]:
    raw = body.get("allowed_ips")
    if raw is None:
        return "字段 allowed_ips 必填（字符串数组；空数组表示不限制）", None
    if isinstance(raw, str):
        raw = [item.strip() for item in raw.replace("\n", ",").split(",") if item.strip()]
    if not isinstance(raw, list) or any(not isinstance(item, str) for item in raw):
        return "字段 allowed_ips 必须为字符串数组", None

    entries = [item.strip() for item in raw if item.strip()]
    try:
        networks = parse_ip_networks(entries, "API_ALLOWED_IPS")
    except ValueError as exc:
        return str(exc), None

    # 仅 API Key 调用方保存时强制包含自身 IP；WebUI 会话不套白名单
    if networks and require_caller_in_list:
        try:
            addr = ipaddress.ip_address(str(current_client_ip or "").strip())
        except ValueError:
            return "无法识别当前调用方 IP，拒绝更新白名单以免锁死", None
        if not any(addr in network for network in networks):
            return (
                f"新白名单必须包含当前调用方 IP（{current_client_ip}），否则会立即失去 API 调用权限",
                None,
            )

    return None, {"allowed_ips": entries}


def apply_access_control_update(values: Dict[str, object]) -> None:
    runtime_store.set("API_ALLOWED_IPS", list(values["allowed_ips"]))


def build_access_control_settings_data(*, allowed_ips: Optional[List[str]] = None) -> Dict[str, object]:
    ips = (
        list(allowed_ips)
        if allowed_ips is not None
        else [str(item).strip() for item in (config.API_ALLOWED_IPS or []) if str(item).strip()]
    )
    return {"allowed_ips": ips, "enabled": bool(ips)}
