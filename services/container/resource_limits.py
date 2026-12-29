"""容器资源限制（memory / cpu）解析与校验。"""
import re
from typing import Any, Dict

from core.exceptions import ValidationError

_MEMORY_LIMIT_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*([bkmg]b?)?$", re.IGNORECASE)
_MEMORY_UNIT_BYTES = {
    "": 1, "b": 1,
    "k": 1024, "kb": 1024,
    "m": 1024 ** 2, "mb": 1024 ** 2,
    "g": 1024 ** 3, "gb": 1024 ** 3,
}
_MAX_MEMORY_BYTES = 64 * 1024 ** 3
_MAX_CPU_CORES = 64.0


def normalize_memory_limit(raw: Any, *, field: str = "memory_limit") -> str:
    """校验内存限制并返回规范化字符串，支持 512m / 2g / 字节数。"""
    if isinstance(raw, bool):
        raise ValidationError(f"{field} 格式非法，示例: 512m / 2g / 1048576")
    if isinstance(raw, (int, float)):
        text = str(int(raw))
    else:
        text = str(raw).strip()
    if not text:
        raise ValidationError(f"{field} 不能为空")
    match = _MEMORY_LIMIT_RE.match(text)
    if not match:
        raise ValidationError(f"{field} 格式非法，示例: 512m / 2g / 1048576")
    amount = float(match.group(1))
    unit = (match.group(2) or "").lower()
    if amount * _MEMORY_UNIT_BYTES[unit] > _MAX_MEMORY_BYTES:
        raise ValidationError(f"{field} 超过单容器上限 {_MAX_MEMORY_BYTES // (1024 ** 3)}G")
    return text


def normalize_cpu_limit(raw: Any, *, field: str = "cpu_limit") -> float:
    """校验 CPU 核数限制并返回 float。"""
    if isinstance(raw, bool):
        raise ValidationError(f"{field} 必须是数字")
    try:
        cpu_limit = float(raw)
    except (ValueError, TypeError):
        raise ValidationError(f"{field} 必须是数字")
    if cpu_limit <= 0:
        raise ValidationError(f"{field} 必须大于 0")
    if cpu_limit > _MAX_CPU_CORES:
        raise ValidationError(f"{field} 超过单容器上限 {_MAX_CPU_CORES:g} 核")
    return cpu_limit


def normalize_cpu_shares(raw: Any, *, field: str = "cpu_shares") -> int:
    """校验 CPU 权重（cpu_shares）并返回 int。"""
    if isinstance(raw, bool) or (isinstance(raw, float) and not raw.is_integer()):
        raise ValidationError(f"{field} 必须是整数")
    try:
        cpu_shares = int(raw)
    except (ValueError, TypeError):
        raise ValidationError(f"{field} 必须是整数")
    if cpu_shares < 0:
        raise ValidationError(f"{field} 不能为负数")
    return cpu_shares


def extract_resource_limits(data: Dict[str, Any]) -> Dict[str, Any]:
    resource_limits: Dict[str, Any] = {}

    memory_limit = data.get("memory_limit", data.get("mem_limit"))
    if memory_limit is not None:
        resource_limits["memory_limit"] = normalize_memory_limit(memory_limit)

    cpu_limit_raw = data.get("cpu_limit")
    if cpu_limit_raw is not None:
        resource_limits["cpu_limit"] = normalize_cpu_limit(cpu_limit_raw)

    cpu_shares_raw = data.get("cpu_shares")
    if cpu_shares_raw is not None:
        resource_limits["cpu_shares"] = normalize_cpu_shares(cpu_shares_raw)

    return resource_limits
