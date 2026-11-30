"""API 认证路由（HttpOnly Cookie Session）。"""
import hmac
import logging

from flask import Blueprint, make_response, request

from config import config
from config.credentials import update_api_key
from core.responses import error, success
from middleware import rate_limit, validate_json
from middleware.auth import require_api_key
from middleware.auth_guard import (
    clear_auth_failures,
    is_auth_failure_blocked,
    record_auth_failure,
)
from middleware.csrf import (
    apply_csrf_cookie,
    clear_csrf_cookie,
    csrf_enabled,
    ensure_csrf_token,
    generate_csrf_token,
    validate_csrf_for_session_request,
)
from middleware.ip import get_client_ip, is_api_caller_allowed
from middleware.login_ticket import build_login_url, consume_login_ticket, create_login_ticket
from middleware.session import (
    create_session_token,
    read_session_token_from_request,
    revoke_all_sessions,
    revoke_session_token,
    session_cookie_enabled,
    session_cookie_name,
    verify_session_token,
)

bp = Blueprint("auth", __name__, url_prefix="/api/v1/auth")
logger = logging.getLogger(__name__)


def _cookie_kwargs(*, clear: bool = False) -> dict:
    return {
        "httponly": True,
        "secure": bool(getattr(config, "API_SESSION_COOKIE_SECURE", not config.DEBUG)),
        "samesite": getattr(config, "API_SESSION_COOKIE_SAMESITE", "Lax"),
        "max_age": 0 if clear else int(getattr(config, "API_SESSION_TTL_SEC", 86400) or 86400),
        "path": "/",
    }


def _apply_session_cookie(response, token: str):
    response.set_cookie(session_cookie_name(), token, **_cookie_kwargs())
    return response


def _clear_session_cookie(response):
    response.set_cookie(session_cookie_name(), "", **_cookie_kwargs(clear=True))
    return response


def _issue_session_response(message: str = "登录成功"):
    data = {"authenticated": True}
    csrf_token = generate_csrf_token() if csrf_enabled() else None
    if csrf_token:
        data["csrf_token"] = csrf_token
    response = make_response(success(data, message))
    _apply_session_cookie(response, create_session_token())
    if csrf_token:
        apply_csrf_cookie(response, csrf_token)
    return response


def _clear_auth_response(payload, message: str = "成功"):
    response = make_response(success(payload, message))
    _clear_session_cookie(response)
    clear_csrf_cookie(response)
    return response


def _reject_disallowed_ip(client_ip: str):
    if is_api_caller_allowed(client_ip):
        return None
    logger.warning("来源 IP 不在白名单: %s", client_ip)
    return error("来源 IP 不在允许列表中", 403)


@bp.route("/session", methods=["GET"])
@rate_limit(max_per_min=60)
def get_session_status():
    if not session_cookie_enabled():
        return success({"authenticated": False, "mode": "header"})
    authenticated = verify_session_token(read_session_token_from_request(request) or "")
    data = {"authenticated": authenticated, "mode": "cookie"}
    if authenticated and csrf_enabled():
        csrf_token = ensure_csrf_token(request)
        data["csrf_token"] = csrf_token
        response = make_response(success(data))
        apply_csrf_cookie(response, csrf_token)
        return response
    return success(data)


@bp.route("/login", methods=["POST"])
@rate_limit(max_per_min=30)
@validate_json(required=["api_key"])
def login_with_api_key():
    if not session_cookie_enabled():
        return error("当前未启用 Cookie Session 认证", 400)
    if not config.API_KEY:
        return error("API认证配置错误", 500)

    client_ip = get_client_ip()
    denied = _reject_disallowed_ip(client_ip)
    if denied:
        return denied
    if is_auth_failure_blocked(client_ip):
        return error("认证失败次数过多，请稍后再试", 429)

    api_key = str((request.get_json() or {}).get("api_key") or "").strip()
    if not api_key:
        # 空值属于请求参数错误，不应计入认证失败次数，也不必走恒定时间比较
        return error("API Key 不能为空", 400)
    if not hmac.compare_digest(api_key, config.API_KEY):
        logger.warning("Cookie 登录失败 | IP: %s", client_ip)
        record_auth_failure(client_ip)
        return error("API密钥无效", 401)

    clear_auth_failures(client_ip)
    return _issue_session_response()


@bp.route("/login-ticket", methods=["POST"])
@rate_limit(max_per_min=20)
@require_api_key
def issue_login_ticket():
    if not session_cookie_enabled():
        return error("当前未启用 Cookie Session 认证", 400)

    payload = request.get_json(silent=True) or {}
    ticket, expires_in = create_login_ticket(payload.get("ttl_sec"))
    panel_base = str(payload.get("panel_base") or "").strip() or request.url_root.rstrip("/")
    return success({
        "ticket": ticket,
        "expires_in": expires_in,
        "login_url": build_login_url(panel_base, ticket),
    }, "登录票已签发")


@bp.route("/exchange-ticket", methods=["POST"])
@rate_limit(max_per_min=30)
@validate_json(required=["ticket"])
def exchange_login_ticket():
    if not session_cookie_enabled():
        return error("当前未启用 Cookie Session 认证", 400)

    client_ip = get_client_ip()
    denied = _reject_disallowed_ip(client_ip)
    if denied:
        return denied
    if is_auth_failure_blocked(client_ip):
        return error("认证失败次数过多，请稍后再试", 429)

    ticket = str((request.get_json() or {}).get("ticket") or "").strip()
    if not consume_login_ticket(ticket):
        record_auth_failure(client_ip)
        return error("登录票无效或已过期", 401)

    clear_auth_failures(client_ip)
    return _issue_session_response()


@bp.route("/logout", methods=["POST"])
@rate_limit(max_per_min=30)
def logout_session():
    token = read_session_token_from_request(request)
    if verify_session_token(token or ""):
        if csrf_enabled() and not validate_csrf_for_session_request(request):
            return error("CSRF 校验失败", 403)
        revoke_session_token(token or "")
    return _clear_auth_response({"authenticated": False}, "已退出登录")


@bp.route("/logout-all", methods=["POST"])
@rate_limit(max_per_min=10)
@require_api_key
def logout_all_sessions():
    if not session_cookie_enabled():
        return error("当前未启用 Cookie Session 认证", 400)
    epoch = revoke_all_sessions()
    logger.warning("已吊销全部会话（epoch=%s）", epoch)
    return _clear_auth_response({"epoch": epoch}, "已吊销全部会话")


@bp.route("/session", methods=["DELETE"])
@rate_limit(max_per_min=10)
@require_api_key
def revoke_current_session():
    if not session_cookie_enabled():
        return error("当前未启用 Cookie Session 认证", 400)
    revoked = revoke_session_token(read_session_token_from_request(request) or "")
    return _clear_auth_response({"revoked": revoked})


@bp.route("/change-password", methods=["POST"])
@rate_limit(max_per_min=10)
@require_api_key
@validate_json(required=["current_api_key", "new_api_key"])
def change_api_key_password():
    payload = request.get_json() or {}
    current_key = str(payload.get("current_api_key") or "").strip()
    new_key = str(payload.get("new_api_key") or "").strip()

    if not config.API_KEY:
        return error("API认证配置错误", 500)
    if not hmac.compare_digest(current_key, config.API_KEY):
        return error("当前 API Key 不正确", 401)
    if hmac.compare_digest(new_key, config.API_KEY):
        return error("新 API Key 不能与当前相同", 400)
    if len(new_key) < 16:
        return error("新 API Key 长度至少 16 字符", 400)
    if not config.DEBUG:
        from config.settings import _validate_production_secret
        try:
            _validate_production_secret("API_KEY", new_key)
        except ValueError as exc:
            return error(str(exc), 400)

    try:
        path = update_api_key(new_key, base_dir=getattr(config, "ALLOWED_BASE_DIR", None))
    except ValueError as exc:
        return error(str(exc), 400)
    except OSError as exc:
        logger.exception("写入凭证失败")
        return error(f"保存新密钥失败: {exc}", 500)

    config.API_KEY = new_key
    epoch = revoke_all_sessions()
    logger.warning("API Key 已轮换 → %s（epoch=%s）", path, epoch)
    return _clear_auth_response(
        {"epoch": epoch, "credentials_path": str(path)},
        "API Key 已更新，请使用新密钥重新登录",
    )
