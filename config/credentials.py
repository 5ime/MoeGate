"""首次启动凭证：env 未设/占位值 → 读 credentials.json → 随机生成并打印。"""
from __future__ import annotations

import json
import logging
import os
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger(__name__)

_FILENAME = "credentials.json"
_PLACEHOLDERS = frozenset({
    "", "your_secret_api_key", "your_session_signing_secret", "change-me", "changeme",
})
_credentials_path: Optional[Path] = None


def _is_placeholder(value: Optional[str]) -> bool:
    text = str(value or "").strip()
    return not text or text.lower() in _PLACEHOLDERS


def _secret(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def _candidate_dirs() -> list[Path]:
    dirs: list[Path] = []
    env_base = str(os.getenv("ALLOWED_BASE_DIR") or "").strip()
    if env_base:
        dirs.append(Path(env_base))
    dirs.append(Path("/data/containers"))
    dirs.append(Path(__file__).resolve().parent.parent / ".moegate-data")
    return dirs


def resolve_credentials_path(base_dir: Optional[str] = None) -> Path:
    if base_dir:
        return Path(base_dir) / ".moegate" / _FILENAME
    for candidate in _candidate_dirs():
        path = candidate / ".moegate" / _FILENAME
        if path.is_file():
            return path
    return _candidate_dirs()[0] / ".moegate" / _FILENAME


def load_credentials_file(path: Optional[Path] = None) -> Dict[str, Any]:
    target = path or resolve_credentials_path()
    if not target.is_file():
        return {}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("读取凭证失败 (%s): %s", target, exc)
        return {}


def save_credentials_file(
    data: Dict[str, Any],
    *,
    base_dir: Optional[str] = None,
    path: Optional[Path] = None,
) -> Path:
    global _credentials_path
    target = path or resolve_credentials_path(base_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {**data, "updated_at": datetime.now(timezone.utc).isoformat()}
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, target)
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    _credentials_path = target
    return target


def _resolve_value(env_key: str, file_key: str, stored: Dict[str, Any]) -> Tuple[Optional[str], str]:
    env_val = os.getenv(env_key)
    if not _is_placeholder(env_val):
        return str(env_val).strip(), "env"
    file_val = stored.get(file_key)
    if isinstance(file_val, str) and not _is_placeholder(file_val):
        return file_val.strip(), "file"
    return None, "none"


def _print_banner(lines: list[str]) -> None:
    border = "=" * 64
    out = sys.stderr if sys.stderr.isatty() or not sys.stdout.isatty() else sys.stdout
    print(border, file=out)
    print("  MoeGate 首次启动凭证（请妥善保存）", file=out)
    print(border, file=out)
    for line in lines:
        print(f"  {line}", file=out)
    print(border, file=out)
    out.flush()


def _apply_env(api_key: str, session_secret: str, basic_user: Optional[str], basic_password: Optional[str]) -> None:
    os.environ["API_KEY"] = api_key
    os.environ["API_SESSION_SECRET"] = session_secret
    if basic_user:
        os.environ["WEBUI_BASIC_AUTH_USER"] = basic_user
    if basic_password:
        os.environ["WEBUI_BASIC_AUTH_PASSWORD"] = basic_password


def bootstrap_credentials() -> Dict[str, str]:
    global _credentials_path

    path = resolve_credentials_path()
    stored = load_credentials_file(path)
    if path.is_file():
        _credentials_path = path

    api_key, key_src = _resolve_value("API_KEY", "api_key", stored)
    session_secret, session_src = _resolve_value("API_SESSION_SECRET", "api_session_secret", stored)
    basic_user, _ = _resolve_value("WEBUI_BASIC_AUTH_USER", "webui_basic_auth_user", stored)
    basic_password, _ = _resolve_value("WEBUI_BASIC_AUTH_PASSWORD", "webui_basic_auth_password", stored)

    generated = False
    banner: list[str] = []

    if not api_key:
        api_key = _secret()
        key_src = "generated"
        generated = True
        banner.append(f"API_KEY={api_key}")

    if not session_secret or session_secret == api_key:
        session_secret = _secret()
        while session_secret == api_key:
            session_secret = _secret()
        session_src = "generated"
        generated = True
        banner.append(f"API_SESSION_SECRET={session_secret}")

    if basic_user and not basic_password:
        basic_password = _secret(18)
        generated = True
        banner.extend([
            f"WEBUI_BASIC_AUTH_USER={basic_user}",
            f"WEBUI_BASIC_AUTH_PASSWORD={basic_password}",
        ])

    _apply_env(api_key, session_secret, basic_user, basic_password)

    merged = {
        **stored,
        "api_key": api_key,
        "api_session_secret": session_secret,
    }
    if basic_user:
        merged["webui_basic_auth_user"] = basic_user
    if basic_password:
        merged["webui_basic_auth_password"] = basic_password
    if generated and "generated_at" not in merged:
        merged["generated_at"] = datetime.now(timezone.utc).isoformat()

    if generated or not path.is_file() or key_src == "file" or session_src == "file":
        try:
            save_credentials_file(merged, path=path)
        except OSError as exc:
            logger.warning("无法持久化凭证到 %s: %s", path, exc)

    if banner:
        banner.append(f"凭证文件: {path}")
        _print_banner(banner)
        logger.warning("已自动生成初始凭证 → %s", path)
    else:
        logger.info("凭证已就绪（api_key=%s session=%s）", key_src, session_src)

    return {
        "api_key": api_key,
        "api_session_secret": session_secret,
        "webui_basic_auth_user": basic_user or "",
        "webui_basic_auth_password": basic_password or "",
        "credentials_path": str(path),
    }


def persist_credentials_to_base_dir(base_dir: str) -> Optional[Path]:
    global _credentials_path
    target = resolve_credentials_path(base_dir)
    current = load_credentials_file(_credentials_path) if _credentials_path else load_credentials_file(target)

    api_key = os.getenv("API_KEY") or current.get("api_key")
    session_secret = os.getenv("API_SESSION_SECRET") or current.get("api_session_secret")
    if not api_key or not session_secret:
        return _credentials_path

    payload = {
        **current,
        "api_key": api_key,
        "api_session_secret": session_secret,
    }
    user = os.getenv("WEBUI_BASIC_AUTH_USER") or current.get("webui_basic_auth_user")
    password = os.getenv("WEBUI_BASIC_AUTH_PASSWORD") or current.get("webui_basic_auth_password")
    if user:
        payload["webui_basic_auth_user"] = user
    if password:
        payload["webui_basic_auth_password"] = password

    try:
        _credentials_path = save_credentials_file(payload, path=target)
        return _credentials_path
    except OSError as exc:
        logger.warning("同步凭证到 ALLOWED_BASE_DIR 失败: %s", exc)
        return _credentials_path


def update_api_key(new_api_key: str, *, base_dir: Optional[str] = None) -> Path:
    key = str(new_api_key or "").strip()
    if len(key) < 16:
        raise ValueError("新 API Key 长度至少 16 字符")
    if _is_placeholder(key):
        raise ValueError("新 API Key 不能使用占位值")

    path = _credentials_path or resolve_credentials_path(base_dir)
    stored = load_credentials_file(path)
    stored["api_key"] = key
    stored.setdefault("api_session_secret", os.getenv("API_SESSION_SECRET") or _secret())
    os.environ["API_KEY"] = key
    return save_credentials_file(stored, path=path)

