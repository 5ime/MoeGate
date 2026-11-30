"""系统设置相关路由。"""

from flask import Blueprint, g, request

import services.runtime_settings as runtime_settings
from core.exceptions import InvalidPathError
from core.responses import error, success
from middleware import rate_limit, require_api_key, validate_json
from middleware.ip import get_client_ip
from utils.path_browser import list_allowed_directories

bp = Blueprint("system_settings", __name__, url_prefix="/api/v1")


@bp.route("/settings/image-source", methods=["GET"])
@require_api_key
@rate_limit(max_per_min=30)
def get_image_source_setting():
    return success(runtime_settings.get_image_source_setting(), "获取镜像源设置成功")


@bp.route("/settings/image-source", methods=["PUT"])
@require_api_key
@validate_json(required=["image_source"])
@rate_limit(max_per_min=20)
def update_image_source_setting():
    validation_error, result = runtime_settings.update_image_source(g.json or {})
    if validation_error:
        return error(validation_error, 400)
    message, data = result
    return success(data, message)


@bp.route("/settings/webui", methods=["GET"])
@require_api_key
@rate_limit(max_per_min=30)
def get_webui_settings():
    return success(runtime_settings.get_webui_settings(), "获取 WebUI 设置成功")


@bp.route("/settings/container-defaults", methods=["GET"])
@require_api_key
@rate_limit(max_per_min=30)
def get_container_defaults_setting():
    return success(runtime_settings.get_container_defaults(), "获取容器默认配置成功")


@bp.route("/settings/container-defaults", methods=["PUT"])
@require_api_key
@validate_json()
@rate_limit(max_per_min=20)
def update_container_defaults_setting():
    validation_error, result = runtime_settings.update_container_defaults(g.json or {})
    if validation_error:
        return error(validation_error, 400)
    message, data = result
    return success(data, message)


@bp.route("/settings/networking", methods=["GET"])
@require_api_key
@rate_limit(max_per_min=30)
def get_networking_settings():
    return success(runtime_settings.get_networking_settings(), "获取网络设置成功")


@bp.route("/settings/webui", methods=["PUT"])
@require_api_key
@validate_json(required=["api_base", "poll_interval_sec"])
@rate_limit(max_per_min=20)
def update_webui_settings():
    validation_error, result = runtime_settings.update_webui_settings(g.json or {})
    if validation_error:
        return error(validation_error, 400)
    message, data = result
    return success(data, message)


@bp.route("/settings/networking", methods=["PUT"])
@require_api_key
@validate_json(required=["compose_managed_subnet_pool", "compose_managed_subnet_prefix"])
@rate_limit(max_per_min=20)
def update_networking_settings():
    validation_error, result = runtime_settings.update_networking_settings(g.json or {})
    if validation_error:
        return error(validation_error, 400)
    message, data = result
    return success(data, message)


@bp.route("/settings/export", methods=["GET"])
@require_api_key
@rate_limit(max_per_min=10)
def export_settings():
    return success(runtime_settings.export_settings(), "配置导出成功")


@bp.route("/settings/import", methods=["POST"])
@require_api_key
@validate_json()
@rate_limit(max_per_min=10)
def import_settings():
    require_self = getattr(g, "auth_method", "api_key") == "api_key"
    validation_error, result = runtime_settings.import_settings(
        g.json or {},
        current_client_ip=get_client_ip(),
        require_caller_in_list=require_self,
    )
    if validation_error:
        return error(validation_error, 400)
    message, data = result
    return success(data, message)


@bp.route("/paths", methods=["GET"])
@require_api_key
@rate_limit(max_per_min=60)
def list_build_paths():
    relative = str(request.args.get("path") or "").strip()
    query = str(request.args.get("q") or "").strip()
    try:
        return success(list_allowed_directories(relative, query=query), "获取目录列表成功")
    except InvalidPathError as exc:
        return error(str(exc), 400)
    except OSError as exc:
        return error(f"读取目录失败: {exc}", 500)


@bp.route("/settings/access-control", methods=["GET"])
@require_api_key
@rate_limit(max_per_min=30)
def get_access_control_setting():
    return success(runtime_settings.get_access_control_settings(), "获取访问控制设置成功")


@bp.route("/settings/access-control", methods=["PUT"])
@require_api_key
@validate_json(required=["allowed_ips"])
@rate_limit(max_per_min=20)
def update_access_control_setting():
    require_self = getattr(g, "auth_method", "api_key") == "api_key"
    validation_error, result = runtime_settings.update_access_control(
        g.json or {},
        current_client_ip=get_client_ip(),
        require_caller_in_list=require_self,
    )
    if validation_error:
        return error(validation_error, 400)
    message, data = result
    return success(data, message)


@bp.route("/settings/traffic-capture", methods=["GET"])
@require_api_key
@rate_limit(max_per_min=30)
def get_traffic_capture_setting():
    return success(runtime_settings.get_traffic_capture_settings(), "获取流量取证设置成功")


@bp.route("/settings/traffic-capture", methods=["PUT"])
@require_api_key
@validate_json()
@rate_limit(max_per_min=20)
def update_traffic_capture_setting():
    validation_error, result = runtime_settings.update_traffic_capture_settings(g.json or {})
    if validation_error:
        return error(validation_error, 400)
    message, data = result
    return success(data, message)


@bp.route("/settings/compose-policy", methods=["GET"])
@require_api_key
@rate_limit(max_per_min=30)
def get_compose_policy_setting():
    return success(runtime_settings.get_compose_policy_settings(), "获取 Compose 策略成功")


@bp.route("/settings/compose-policy", methods=["PUT"])
@require_api_key
@validate_json()
@rate_limit(max_per_min=20)
def update_compose_policy_setting():
    validation_error, result = runtime_settings.update_compose_policy_settings(g.json or {})
    if validation_error:
        return error(validation_error, 400)
    message, data = result
    return success(data, message)


@bp.route("/settings/security-limits", methods=["GET"])
@require_api_key
@rate_limit(max_per_min=30)
def get_security_limits_setting():
    return success(runtime_settings.get_security_limits_settings(), "获取限流与会话设置成功")


@bp.route("/settings/security-limits", methods=["PUT"])
@require_api_key
@validate_json()
@rate_limit(max_per_min=20)
def update_security_limits_setting():
    validation_error, result = runtime_settings.update_security_limits_settings(g.json or {})
    if validation_error:
        return error(validation_error, 400)
    message, data = result
    return success(data, message)
