"""运维类运行态设置：流量取证、Compose 策略、限流与会话。"""

from typing import Dict, Optional, Tuple

from config import config
from services import runtime_store

_SESSION_TTL_MIN = 60
_SESSION_TTL_MAX = 86400 * 30
_RATE_LIMIT_MAX = 6000


def _parse_bool(raw, *, field: str) -> Tuple[Optional[str], Optional[bool]]:
    if isinstance(raw, bool):
        return None, raw
    if isinstance(raw, (int, float)) and raw in (0, 1):
        return None, bool(raw)
    if isinstance(raw, str):
        text = raw.strip().lower()
        if text in ("true", "1", "yes", "on"):
            return None, True
        if text in ("false", "0", "no", "off"):
            return None, False
    return f"字段 {field} 必须为布尔值", None


def _parse_int(raw, *, field: str) -> Tuple[Optional[str], Optional[int]]:
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        return f"字段 {field} 必须为整数", None
    try:
        return None, int(raw)
    except (TypeError, ValueError):
        return f"字段 {field} 必须为整数", None


def build_traffic_capture_settings_data() -> Dict[str, object]:
    return {
        "enabled": bool(getattr(config, "ENABLE_TRAFFIC_CAPTURE", False)),
        "default_capture": bool(getattr(config, "TRAFFIC_CAPTURE_DEFAULT", False)),
        "retention_hours": int(getattr(config, "TRAFFIC_CAPTURE_RETENTION_HOURS", 168) or 0),
        "quota_mb": int(getattr(config, "TRAFFIC_CAPTURE_QUOTA_MB", 1024) or 0),
        "filter": str(getattr(config, "TRAFFIC_CAPTURE_FILTER", "") or ""),
        "rotate_mb": int(getattr(config, "TRAFFIC_CAPTURE_ROTATE_MB", 64) or 64),
        "max_files": int(getattr(config, "TRAFFIC_CAPTURE_MAX_FILES", 8) or 8),
        "storage_ready": bool(
            getattr(config, "TRAFFIC_CAPTURE_VOLUME", None)
            or getattr(config, "TRAFFIC_CAPTURE_HOST_DIR", None)
        ),
    }


def parse_traffic_capture_update(
    body: Dict[str, object],
) -> Tuple[Optional[str], Optional[Dict[str, object]]]:
    values: Dict[str, object] = {}

    for key in ("enabled", "default_capture"):
        if key not in body:
            continue
        err, value = _parse_bool(body[key], field=key)
        if err:
            return err, None
        values[key] = value

    for key in ("retention_hours", "quota_mb", "rotate_mb", "max_files"):
        if key not in body:
            continue
        err, value = _parse_int(body[key], field=key)
        if err:
            return err, None
        values[key] = value

    if "filter" in body:
        raw = body["filter"]
        if raw is None:
            values["filter"] = ""
        elif isinstance(raw, str):
            values["filter"] = raw.strip()
        else:
            return "字段 filter 必须为字符串", None

    if not values:
        return "没有可更新的字段", None

    enabled = bool(values.get("enabled", getattr(config, "ENABLE_TRAFFIC_CAPTURE", False)))
    if enabled and not (
        getattr(config, "TRAFFIC_CAPTURE_VOLUME", None)
        or getattr(config, "TRAFFIC_CAPTURE_HOST_DIR", None)
    ):
        return (
            "启用流量取证前须在 .env 配置 TRAFFIC_CAPTURE_VOLUME 或 TRAFFIC_CAPTURE_HOST_DIR",
            None,
        )

    retention = int(values.get("retention_hours", getattr(config, "TRAFFIC_CAPTURE_RETENTION_HOURS", 168) or 0))
    if retention < 0:
        return "字段 retention_hours 不能为负数（0 表示不自动清理）", None

    quota = int(values.get("quota_mb", getattr(config, "TRAFFIC_CAPTURE_QUOTA_MB", 1024) or 0))
    if quota < 0:
        return "字段 quota_mb 不能为负数（0 表示不限制）", None

    rotate_mb = int(values.get("rotate_mb", getattr(config, "TRAFFIC_CAPTURE_ROTATE_MB", 64) or 64))
    if rotate_mb <= 0:
        return "字段 rotate_mb 必须大于 0", None

    max_files = int(values.get("max_files", getattr(config, "TRAFFIC_CAPTURE_MAX_FILES", 8) or 8))
    if max_files <= 0:
        return "字段 max_files 必须大于 0", None

    return None, values


def apply_traffic_capture_update(values: Dict[str, object]) -> None:
    mapping = {
        "enabled": "ENABLE_TRAFFIC_CAPTURE",
        "default_capture": "TRAFFIC_CAPTURE_DEFAULT",
        "retention_hours": "TRAFFIC_CAPTURE_RETENTION_HOURS",
        "quota_mb": "TRAFFIC_CAPTURE_QUOTA_MB",
        "filter": "TRAFFIC_CAPTURE_FILTER",
        "rotate_mb": "TRAFFIC_CAPTURE_ROTATE_MB",
        "max_files": "TRAFFIC_CAPTURE_MAX_FILES",
    }
    updates = {field_name: values[key] for key, field_name in mapping.items() if key in values}
    runtime_store.set_many(updates)


def build_compose_policy_settings_data() -> Dict[str, object]:
    return {
        "policy": str(getattr(config, "COMPOSE_POLICY", "ctf") or "ctf"),
        "unsupported": str(getattr(config, "COMPOSE_UNSUPPORTED", "warn") or "warn"),
        "dependency_wait_sec": int(getattr(config, "COMPOSE_DEPENDENCY_WAIT_SEC", 20) or 0),
    }


def parse_compose_policy_update(
    body: Dict[str, object],
) -> Tuple[Optional[str], Optional[Dict[str, object]]]:
    values: Dict[str, object] = {}

    if "policy" in body:
        raw = body["policy"]
        if not isinstance(raw, str):
            return "字段 policy 必须为字符串", None
        policy = raw.strip().lower()
        if policy not in ("ctf", "strict"):
            return "字段 policy 仅支持 ctf 或 strict", None
        values["policy"] = policy

    if "unsupported" in body:
        raw = body["unsupported"]
        if not isinstance(raw, str):
            return "字段 unsupported 必须为字符串", None
        unsupported = raw.strip().lower()
        if unsupported not in ("warn", "error"):
            return "字段 unsupported 仅支持 warn 或 error", None
        values["unsupported"] = unsupported

    if "dependency_wait_sec" in body:
        raw = body["dependency_wait_sec"]
        try:
            wait_sec = int(raw)
        except (TypeError, ValueError):
            return "字段 dependency_wait_sec 必须为整数", None
        if wait_sec < 0 or wait_sec > 300:
            return "字段 dependency_wait_sec 须在 0-300 之间", None
        values["dependency_wait_sec"] = wait_sec

    if not values:
        return "没有可更新的字段", None
    return None, values


def apply_compose_policy_update(values: Dict[str, object]) -> None:
    updates: Dict[str, object] = {}
    if "policy" in values:
        updates["COMPOSE_POLICY"] = str(values["policy"])
    if "unsupported" in values:
        updates["COMPOSE_UNSUPPORTED"] = str(values["unsupported"])
    if "dependency_wait_sec" in values:
        updates["COMPOSE_DEPENDENCY_WAIT_SEC"] = int(values["dependency_wait_sec"])
    runtime_store.set_many(updates)


def build_security_limits_settings_data() -> Dict[str, object]:
    return {
        "rate_limit_per_min": int(getattr(config, "RATE_LIMIT_PER_MIN", 60) or 60),
        "auth_failure_limit_per_min": int(getattr(config, "AUTH_FAILURE_LIMIT_PER_MIN", 10) or 10),
        "session_ttl_sec": int(getattr(config, "API_SESSION_TTL_SEC", 86400) or 86400),
    }


def parse_security_limits_update(
    body: Dict[str, object],
) -> Tuple[Optional[str], Optional[Dict[str, object]]]:
    values: Dict[str, object] = {}

    if "rate_limit_per_min" in body:
        err, value = _parse_int(body["rate_limit_per_min"], field="rate_limit_per_min")
        if err:
            return err, None
        if value <= 0 or value > _RATE_LIMIT_MAX:
            return f"字段 rate_limit_per_min 必须在 1 到 {_RATE_LIMIT_MAX} 之间", None
        values["rate_limit_per_min"] = value

    if "auth_failure_limit_per_min" in body:
        err, value = _parse_int(body["auth_failure_limit_per_min"], field="auth_failure_limit_per_min")
        if err:
            return err, None
        if value <= 0 or value > _RATE_LIMIT_MAX:
            return f"字段 auth_failure_limit_per_min 必须在 1 到 {_RATE_LIMIT_MAX} 之间", None
        values["auth_failure_limit_per_min"] = value

    if "session_ttl_sec" in body:
        err, value = _parse_int(body["session_ttl_sec"], field="session_ttl_sec")
        if err:
            return err, None
        if value < _SESSION_TTL_MIN or value > _SESSION_TTL_MAX:
            return (
                f"字段 session_ttl_sec 必须在 {_SESSION_TTL_MIN} 到 {_SESSION_TTL_MAX} 秒之间",
                None,
            )
        values["session_ttl_sec"] = value

    if not values:
        return "没有可更新的字段", None
    return None, values


def apply_security_limits_update(values: Dict[str, object]) -> None:
    updates: Dict[str, object] = {}
    if "rate_limit_per_min" in values:
        updates["RATE_LIMIT_PER_MIN"] = int(values["rate_limit_per_min"])
    if "auth_failure_limit_per_min" in values:
        updates["AUTH_FAILURE_LIMIT_PER_MIN"] = int(values["auth_failure_limit_per_min"])
    if "session_ttl_sec" in values:
        updates["API_SESSION_TTL_SEC"] = int(values["session_ttl_sec"])
    runtime_store.set_many(updates)
