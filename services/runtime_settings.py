"""运行态设置更新服务：解析、应用与响应组装。"""

from datetime import datetime, timezone
from typing import Dict, Optional, Tuple

from config import config
from services import runtime_store
from utils.frp_settings import (
    apply_frp_settings_update,
    build_frp_settings_data,
    parse_frp_settings_update,
)
from utils.ops_settings import (
    apply_compose_policy_update,
    apply_security_limits_update,
    apply_traffic_capture_update,
    build_compose_policy_settings_data,
    build_security_limits_settings_data,
    build_traffic_capture_settings_data,
    parse_compose_policy_update,
    parse_security_limits_update,
    parse_traffic_capture_update,
)
from utils.system_alert_settings import (
    apply_alert_webhook_update,
    build_alert_webhook_settings_data,
)
from utils.system_settings import (
    apply_access_control_update,
    apply_container_defaults_update,
    apply_networking_settings_update,
    apply_webui_settings_update,
    build_access_control_settings_data,
    build_container_defaults_data,
    build_image_source_setting_data,
    build_networking_settings_data,
    build_webui_settings_data,
    parse_access_control_update,
    parse_container_defaults_update,
    parse_image_source_update,
    parse_networking_settings_update,
    parse_webui_settings_update,
)


def _finalize_update(data: Dict[str, object], success_label: str) -> Tuple[str, Dict[str, object]]:
    """在成功文案里说明本次变更是否落盘，避免用户误以为重启后一定保留。"""
    if getattr(config, "RUNTIME_STORE_PERSIST", False):
        return f"{success_label}（已持久化）", data
    return f"{success_label}（仅当前进程生效）", data


def update_image_source(body: Dict[str, object]) -> Tuple[Optional[str], Optional[Tuple[str, Dict[str, object]]]]:
    validation_error, values = parse_image_source_update(body)
    if validation_error:
        return validation_error, None

    updates = {}
    if "image_source" in values:
        updates["IMAGE_SOURCE"] = values["image_source"] or None
    if "allow_build_image_reuse" in values:
        updates["ALLOW_BUILD_IMAGE_REUSE"] = bool(values["allow_build_image_reuse"])
    runtime_store.set_many(updates)

    data = build_image_source_setting_data(
        image_source=None if "image_source" not in values else str(values["image_source"] or ""),
        allow_build_image_reuse=(
            None if "allow_build_image_reuse" not in values else bool(values["allow_build_image_reuse"])
        ),
    )
    return None, _finalize_update(data, "镜像源设置更新成功")


def update_webui_settings(body: Dict[str, object]) -> Tuple[Optional[str], Optional[Tuple[str, Dict[str, object]]]]:
    validation_error, values = parse_webui_settings_update(body)
    if validation_error:
        return validation_error, None

    apply_webui_settings_update(values)
    data = build_webui_settings_data(
        api_base=values["api_base"],
        poll_interval_sec=values["poll_interval_sec"],
        max_containers=values.get("max_containers"),
        max_renew_times=values.get("max_renew_times"),
    )
    return None, _finalize_update(data, "WebUI 设置更新成功")


def update_networking_settings(body: Dict[str, object]) -> Tuple[Optional[str], Optional[Tuple[str, Dict[str, object]]]]:
    validation_error, values = parse_networking_settings_update(body)
    if validation_error:
        return validation_error, None

    apply_networking_settings_update(values)
    data = build_networking_settings_data(
        compose_managed_subnet_pool=values["compose_managed_subnet_pool"],
        compose_managed_subnet_prefix=values["compose_managed_subnet_prefix"],
    )
    return None, _finalize_update(data, "网络设置更新成功")


def update_alert_webhook(body: Dict[str, object]) -> Tuple[Optional[str], Optional[Tuple[str, Dict[str, object]]]]:
    validation_error, applied = apply_alert_webhook_update(body)
    if validation_error:
        return validation_error, None

    data = {
        "webhook_url": applied["webhook_url_masked"],
        "webhook_url_set": bool(applied["webhook_url"]),
        "webhook_timeout": applied["webhook_timeout"],
        "enabled_categories": applied["enabled_categories"],
        "available_categories": build_alert_webhook_settings_data()["available_categories"],
    }
    return None, _finalize_update(data, "告警 Webhook 设置更新成功")


def update_container_defaults(body: Dict[str, object]) -> Tuple[Optional[str], Optional[Tuple[str, Dict[str, object]]]]:
    validation_error, values = parse_container_defaults_update(body)
    if validation_error:
        return validation_error, None

    apply_container_defaults_update(values)
    return None, _finalize_update(build_container_defaults_data(), "容器默认配置更新成功")


def get_image_source_setting() -> Dict[str, object]:
    return build_image_source_setting_data()


def get_webui_settings() -> Dict[str, object]:
    return build_webui_settings_data()


def get_container_defaults() -> Dict[str, object]:
    return build_container_defaults_data()


def get_networking_settings() -> Dict[str, object]:
    return build_networking_settings_data()


def get_alert_webhook_settings() -> Dict[str, object]:
    return build_alert_webhook_settings_data()


def get_frp_settings() -> Dict[str, object]:
    return build_frp_settings_data()


def update_frp_settings(body: Dict[str, object]) -> Tuple[Optional[str], Optional[Tuple[str, Dict[str, object]]]]:
    validation_error, updates = parse_frp_settings_update(body)
    if validation_error:
        return validation_error, None

    apply_frp_settings_update(updates)
    data = build_frp_settings_data()
    return None, _finalize_update(data, "FRP设置更新成功")


def get_access_control_settings() -> Dict[str, object]:
    return build_access_control_settings_data()


def update_access_control(
    body: Dict[str, object],
    *,
    current_client_ip: str,
    require_caller_in_list: bool = True,
) -> Tuple[Optional[str], Optional[Tuple[str, Dict[str, object]]]]:
    validation_error, values = parse_access_control_update(
        body,
        current_client_ip=current_client_ip,
        require_caller_in_list=require_caller_in_list,
    )
    if validation_error:
        return validation_error, None
    apply_access_control_update(values)
    return None, _finalize_update(
        build_access_control_settings_data(allowed_ips=list(values["allowed_ips"])),
        "访问控制白名单更新成功",
    )


def get_traffic_capture_settings() -> Dict[str, object]:
    return build_traffic_capture_settings_data()


def update_traffic_capture_settings(
    body: Dict[str, object],
) -> Tuple[Optional[str], Optional[Tuple[str, Dict[str, object]]]]:
    validation_error, values = parse_traffic_capture_update(body)
    if validation_error:
        return validation_error, None
    apply_traffic_capture_update(values)
    return None, _finalize_update(build_traffic_capture_settings_data(), "流量取证设置更新成功")


def get_compose_policy_settings() -> Dict[str, object]:
    return build_compose_policy_settings_data()


def update_compose_policy_settings(
    body: Dict[str, object],
) -> Tuple[Optional[str], Optional[Tuple[str, Dict[str, object]]]]:
    validation_error, values = parse_compose_policy_update(body)
    if validation_error:
        return validation_error, None
    apply_compose_policy_update(values)
    return None, _finalize_update(build_compose_policy_settings_data(), "Compose 策略更新成功")


def get_security_limits_settings() -> Dict[str, object]:
    return build_security_limits_settings_data()


def update_security_limits_settings(
    body: Dict[str, object],
) -> Tuple[Optional[str], Optional[Tuple[str, Dict[str, object]]]]:
    validation_error, values = parse_security_limits_update(body)
    if validation_error:
        return validation_error, None
    apply_security_limits_update(values)
    return None, _finalize_update(build_security_limits_settings_data(), "限流与会话设置更新成功")


def _export_frp_settings() -> Dict[str, object]:
    """导出 FRP 设置；密码只保留是否已配置，不落明文。"""
    data = dict(build_frp_settings_data())
    data.pop("admin_password", None)
    return data


def _export_traffic_capture_settings() -> Dict[str, object]:
    """导出取证设置；``storage_ready`` 为派生只读字段，导入时忽略。"""
    data = dict(build_traffic_capture_settings_data())
    data.pop("storage_ready", None)
    return data


def export_settings() -> Dict[str, object]:
    """导出可迁移配置（不含任何凭证：API Key、webhook URL、仓库密码都不出现）。"""
    alert_timeout = int(config.ALERT_WEBHOOK_TIMEOUT or 5)
    return {
        "schema": 2,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "container_defaults": build_container_defaults_data(),
        "webui": build_webui_settings_data(),
        "networking": build_networking_settings_data(),
        "image_source": build_image_source_setting_data(),
        "alerts": {
            "webhook_timeout": alert_timeout,
            "webhook_configured": bool(config.ALERT_WEBHOOK_URL),
            "enabled_categories": list(getattr(config, "ALERT_ENABLED_CATEGORIES", []) or []),
        },
        "access_control": build_access_control_settings_data(),
        "traffic_capture": _export_traffic_capture_settings(),
        "compose_policy": build_compose_policy_settings_data(),
        "security_limits": build_security_limits_settings_data(),
        "frp": _export_frp_settings(),
    }


def import_settings(
    body: Dict[str, object],
    *,
    current_client_ip: str = "",
    require_caller_in_list: bool = True,
) -> Tuple[Optional[str], Optional[Tuple[str, Dict[str, object]]]]:
    """按段落导入配置；每段独立校验，失败只影响自己。

    只接受已知段落，未知键忽略；凭证类字段（webhook URL、仓库密码、API Key）
    不在导出范围内，因此导入也不会改它们。
    """
    if not isinstance(body, dict) or not body:
        return "导入内容为空或格式非法", None

    applied = []
    errors = []

    def _run(label, func):
        try:
            validation_error, result = func()
        except Exception as exc:  # 单段异常不阻断其余段落
            errors.append(f"{label}: {exc}")
            return
        if validation_error:
            errors.append(f"{label}: {validation_error}")
            return
        applied.append(label)

    if isinstance(body.get("container_defaults"), dict):
        _run("容器默认值", lambda: update_container_defaults(body["container_defaults"]))
    if isinstance(body.get("webui"), dict):
        _run("WebUI", lambda: update_webui_settings(body["webui"]))
    if isinstance(body.get("networking"), dict):
        _run("网络地址池", lambda: update_networking_settings(body["networking"]))
    if isinstance(body.get("image_source"), dict):
        _run("镜像源", lambda: update_image_source(body["image_source"]))
    if isinstance(body.get("access_control"), dict):
        _run(
            "访问控制",
            lambda: update_access_control(
                body["access_control"],
                current_client_ip=current_client_ip,
                require_caller_in_list=require_caller_in_list,
            ),
        )
    if isinstance(body.get("alerts"), dict):
        alerts_body = {}
        raw_alerts = body["alerts"]
        if "webhook_timeout" in raw_alerts:
            alerts_body["webhook_timeout"] = raw_alerts.get("webhook_timeout")
        if "enabled_categories" in raw_alerts:
            alerts_body["enabled_categories"] = raw_alerts.get("enabled_categories")
        if alerts_body:
            _run("告警", lambda: update_alert_webhook(alerts_body))
    if isinstance(body.get("traffic_capture"), dict):
        traffic_body = {
            key: value
            for key, value in body["traffic_capture"].items()
            if key != "storage_ready"
        }
        if traffic_body:
            _run("流量取证", lambda: update_traffic_capture_settings(traffic_body))
    if isinstance(body.get("compose_policy"), dict):
        _run("Compose 策略", lambda: update_compose_policy_settings(body["compose_policy"]))
    if isinstance(body.get("security_limits"), dict):
        _run("限流与会话", lambda: update_security_limits_settings(body["security_limits"]))
    if isinstance(body.get("frp"), dict):
        frp_body = {
            key: value
            for key, value in body["frp"].items()
            if key not in ("admin_password", "admin_password_set")
        }
        if frp_body:
            _run("FRP", lambda: update_frp_settings(frp_body))

    if not applied and errors:
        return "导入失败：" + "；".join(errors), None

    summary = {
        "applied": applied,
        "errors": errors,
    }
    label = "配置导入完成" if not errors else f"部分配置导入完成（{len(errors)} 项失败）"
    return None, _finalize_update(summary, label)
