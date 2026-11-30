"""Compose bind mount 解析与路径校验。"""
import logging
import os
from typing import Any, Dict, Tuple

from core.exceptions import InvalidPathError, ValidationError
from services.container.compose_policy import blocked_volume_reason
from utils.path_validator import validate_path

logger = logging.getLogger(__name__)


def _is_bind_source(source: str) -> bool:
    text = str(source or "").strip()
    if not text:
        return False
    if text.startswith((".", "/", "~")):
        return True
    if len(text) > 1 and text[1] == ":":
        return True
    return False


def _parse_volume_entry(item: Any) -> Tuple[str, str, str]:
    """解析 volume 条目，返回 (source, target, mode)。"""
    if isinstance(item, dict):
        vol_type = str(item.get("type") or "volume").strip().lower()
        if vol_type and vol_type != "bind":
            raise ValidationError(f"不支持的 volume 类型: {vol_type}，MoeGate 仅支持 bind mount")
        source = str(item.get("source") or "").strip()
        target = str(item.get("target") or "").strip()
        if not source or not target:
            raise ValidationError("bind volume 必须同时指定 source 与 target")
        mode = "ro" if item.get("read_only") else str(item.get("mode") or "rw").strip() or "rw"
        return source, target, mode

    if isinstance(item, str):
        text = item.strip()
        if not text:
            raise ValidationError("volume 条目不能为空")
        parts = text.split(":")
        if len(parts) < 2:
            raise ValidationError(f"volume 格式无效: {item}")
        source = parts[0].strip()
        target = parts[1].strip()
        mode = parts[2].strip() if len(parts) > 2 else "rw"
        if not source or not target:
            raise ValidationError(f"volume 格式无效: {item}")
        return source, target, mode

    raise ValidationError(f"volume 配置格式无效: {item!r}")


def _maybe_create_bind_dir(candidate: str) -> bool:
    """按 docker compose 的语义补齐缺失的目录型 bind 源。

    `docker compose` 遇到不存在的 bind 源会自己建一个空目录，所以 `- ./data:/data`
    在样例里随处可见。MoeGate 之前直接报"路径不存在"，等于凭空多了一条部署要求。
    这里只补没有扩展名的路径：`./data`、`./logs`、`./nginx` 这类几乎必然是目录；
    而 `./flag.txt` 这种带后缀的缺失更像配置写错，报错比默默建一个同名目录更有用。
    """
    if os.path.splitext(os.path.basename(candidate))[1]:
        return False
    parent = os.path.dirname(candidate)
    try:
        # 父目录必须本来就在允许目录内，不能靠 mkdir 把路径探出去
        validate_path(parent)
    except InvalidPathError:
        return False
    try:
        os.makedirs(candidate, exist_ok=True)
    except OSError as exc:
        logger.debug("创建 bind 源目录失败: %s, err=%s", candidate, exc)
        return False
    logger.info("bind 源目录不存在，已按 compose 语义创建: %s", candidate)
    return True


def _resolve_bind_source(source: str, compose_dir: str) -> str:
    text = str(source or "").strip()
    if os.path.isabs(text):
        candidate = os.path.normpath(text)
    else:
        candidate = os.path.normpath(os.path.join(compose_dir, text))
    try:
        return validate_path(candidate)
    except InvalidPathError as exc:
        if not _maybe_create_bind_dir(candidate):
            raise ValidationError(str(exc)) from exc
    return validate_path(candidate)


def resolve_compose_service_volumes(
    compose_path: str,
    service_name: str,
    service: Dict[str, Any],
) -> Dict[str, Dict[str, str]]:
    """将 compose service.volumes 解析为 Docker SDK volumes 字典。"""
    raw_volumes = service.get("volumes") or []
    if not raw_volumes:
        return {}

    compose_dir = os.path.dirname(os.path.abspath(compose_path))
    resolved: Dict[str, Dict[str, str]] = {}

    for item in raw_volumes:
        source, target, mode = _parse_volume_entry(item)
        if not _is_bind_source(source):
            raise ValidationError(
                f"Compose 服务 {service_name}: named volume 不受支持（{source}），请使用 bind mount"
            )

        blocked = blocked_volume_reason(f"{source}:{target}")
        if blocked:
            raise ValidationError(f"Compose 服务 {service_name}: {blocked}")

        host_path = _resolve_bind_source(source, compose_dir)
        if host_path in resolved:
            raise ValidationError(f"Compose 服务 {service_name}: 重复挂载宿主机路径 {host_path}")

        bind_mode = "ro" if str(mode).lower() in ("ro", "readonly") else "rw"
        resolved[host_path] = {"bind": target, "mode": bind_mode}

    return resolved
