"""调用者身份：把"谁下的靶机"变成服务端能验证的事实。

MoeGate 本身就是节点，身份由 API 调用方用共享密钥签名声明，人不在这个进程里登录。

```
X-MoeGate-User:  alice
X-MoeGate-Realm: contest-2026      # 可选，默认 "default"
X-MoeGate-Ts:    1733000000        # Unix 秒，允许 ±300 秒
X-MoeGate-Sign:  hex(hmac_sha256(secret, f"{user}\n{realm}\n{ts}"))
```

未配置 `MOEGATE_NODE_SECRET` 时退出归属隔离：单密钥、全可见。
"""
import hashlib
import hmac
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Optional

from flask import Request, g

from config import config

logger = logging.getLogger(__name__)

USER_HEADER = "X-MoeGate-User"
REALM_HEADER = "X-MoeGate-Realm"
TS_HEADER = "X-MoeGate-Ts"
SIGN_HEADER = "X-MoeGate-Sign"

_SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9_.@:-]{1,64}$")
DEFAULT_REALM = "default"
CLOCK_SKEW_SEC = 300


@dataclass(frozen=True)
class Identity:
    """一次请求的服务端确认身份。"""

    user: str
    realm: str = DEFAULT_REALM
    source: str = "node"
    # 是否按归属隔离；False 表示全可见（管理员/未启用身份）
    scoped: bool = field(default=True, compare=False)

    @property
    def label_value(self) -> str:
        """写进容器标签 `moegate.owner` 的值。"""
        return f"{self.realm}/{self.user}"

    def owns(self, owner_label: Optional[str]) -> bool:
        label = str(owner_label or "").strip()
        if not label:
            return False
        return label == self.label_value


SHARED_IDENTITY = Identity(user="*", realm=DEFAULT_REALM, source="api_key", scoped=False)


def enabled() -> bool:
    return bool(str(getattr(config, "MOEGATE_NODE_SECRET", "") or "").strip())


def require_identity() -> bool:
    return enabled() and bool(getattr(config, "MOEGATE_REQUIRE_IDENTITY", True))


def current() -> Identity:
    """当前请求的身份；无请求上下文或无身份时返回共享身份（全可见）。"""
    try:
        identity = getattr(g, "identity", None)
    except RuntimeError:
        return SHARED_IDENTITY
    return identity if isinstance(identity, Identity) else SHARED_IDENTITY


def scope_active() -> bool:
    """当前请求是否需要按归属过滤。"""
    identity = current()
    return (
        enabled()
        and identity.scoped
        and bool(getattr(config, "MOEGATE_ENFORCE_OWNERSHIP", True))
    )


def owner_allowed(owner_label: Optional[str]) -> bool:
    """当前身份能否操作该容器。"""
    if not scope_active():
        return True
    return current().owns(owner_label)


def _sign(secret: str, user: str, realm: str, ts: str) -> str:
    payload = f"{user}\n{realm}\n{ts}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def _signed_identity(request: Request) -> Optional[Identity]:
    user = str(request.headers.get(USER_HEADER) or "").strip()
    if not user:
        return None
    realm = str(request.headers.get(REALM_HEADER) or "").strip() or DEFAULT_REALM
    ts = str(request.headers.get(TS_HEADER) or "").strip()
    sign = str(request.headers.get(SIGN_HEADER) or "").strip().lower()

    if not ts.isdigit() or not sign:
        return None
    if abs(time.time() - int(ts)) > CLOCK_SKEW_SEC:
        logger.warning("身份签名时间戳超出允许窗口: ts=%s", ts)
        return None
    if not _SAFE_TOKEN_RE.match(user) or not _SAFE_TOKEN_RE.match(realm):
        logger.warning("身份含非法字符，已拒绝: user=%r realm=%r", user, realm)
        return None

    expected = _sign(str(config.MOEGATE_NODE_SECRET).strip(), user, realm, ts)
    if not hmac.compare_digest(expected, sign):
        logger.warning("身份签名校验失败: user=%s realm=%s", user, realm)
        return None
    return Identity(user=user, realm=realm, source="node")


def resolve_identity(request: Request, auth_method: str) -> Optional[Identity]:
    """认证通过后解析身份；None 表示要求签名但请求没带合法签名。"""
    if not enabled():
        return SHARED_IDENTITY

    identity = _signed_identity(request)
    if identity is not None:
        return identity

    # WebUI 会话已证明持有主密钥，按管理员处理（全可见）
    if auth_method == "session":
        return Identity(user="admin", realm=DEFAULT_REALM, source="session", scoped=False)

    if require_identity():
        return None

    logger.debug("未签名请求按管理员处理（auth=%s）", auth_method)
    return Identity(user="admin", realm=DEFAULT_REALM, source=auth_method, scoped=False)


def bind_to_request(identity: Identity) -> None:
    """把身份挂到 g，供审计与业务层读取。"""
    g.identity = identity


def signing_headers(secret: str, user: str, realm: str = DEFAULT_REALM, ts: Optional[int] = None) -> dict:
    """签名头生成器（调用方与测试共用）。"""
    moment = str(int(time.time() if ts is None else ts))
    return {
        USER_HEADER: user,
        REALM_HEADER: realm,
        TS_HEADER: moment,
        SIGN_HEADER: _sign(secret, user, realm, moment),
    }
