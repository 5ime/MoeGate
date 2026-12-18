"""应用配置"""
import ipaddress
import logging
import os
import re
from dataclasses import dataclass, field
from typing import List, Optional

from dotenv import load_dotenv

from core.version import VERSION as PACKAGE_VERSION

from .credentials import bootstrap_credentials, persist_credentials_to_base_dir

logger = logging.getLogger(__name__)

load_dotenv()
bootstrap_credentials()


def _get_int_env(key: str, default: int) -> int:
    try:
        value = os.getenv(key)
        return int(value) if value else default
    except (ValueError, TypeError) as e:
        logger.warning("环境变量 %s 的值无法转换为整数，使用默认值 %d: %s", key, default, e)
        return default


def _get_int_env_optional(key: str, default: Optional[int] = None) -> Optional[int]:
    value = os.getenv(key)
    if not value:
        return default
    try:
        return int(value)
    except (ValueError, TypeError) as e:
        logger.warning("环境变量 %s 的值无法转换为整数，使用默认值 %s: %s", key, default, e)
        return default


def _get_bool_env(key: str, default: bool = False) -> bool:
    value = os.getenv(key, str(default)).lower()
    return value in ('true', '1', 'yes', 'on')


def _get_float_env_optional(key: str, default: Optional[float] = None) -> Optional[float]:
    value = os.getenv(key)
    if not value:
        return default
    try:
        return float(value)
    except (ValueError, TypeError) as e:
        logger.warning("环境变量 %s 的值无法转换为浮点数，使用默认值 %s: %s", key, default, e)
        return default


def _get_csv_env(key: str, default: Optional[str] = None) -> list:
    raw = os.getenv(key, default or "")
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


# 与 utils.alert_categories.KNOWN_CATEGORY_IDS 对齐；settings 不反向依赖 utils。
_ALERT_CATEGORY_ORDER = ("container_health", "system_resource", "container_lifecycle")


def _resolve_alert_enabled_categories() -> list:
    """解析启用的告警类别；未设置时默认靶机异常 + 系统资源。"""
    known = set(_ALERT_CATEGORY_ORDER)
    if "ALERT_ENABLED_CATEGORIES" not in os.environ:
        return ["container_health", "system_resource"]
    selected = {item for item in _get_csv_env("ALERT_ENABLED_CATEGORIES") if item in known}
    return [cid for cid in _ALERT_CATEGORY_ORDER if cid in selected]


def _is_absolute_base_dir(path: str) -> bool:
    """判断 ALLOWED_BASE_DIR 是否为绝对路径（跨平台）。

    `os.path.isabs` 在 Windows 上对 `/live/base` 返回 False（盘符相对），
    直接用会把一个 POSIX 绝对路径拼到源码目录后面，变成
    `<src>/E:/.../live/base`。以 / 或 \\ 开头的路径一律按绝对路径处理，
    这样 Linux 容器、Windows 本地、容器内跑 docker-compose 三种情况都一致。
    """
    text = str(path or "").strip()
    if not text:
        return False
    return os.path.isabs(text) or text.startswith(("/", "\\")) or bool(re.match(r"^[A-Za-z]:[\\/]", text))


def parse_ip_networks(entries, field_name: str) -> List[object]:
    """将 IP/CIDR 列表解析为 ip_network（支持单 IP 与 CIDR）。"""
    networks: List[object] = []
    for raw in entries or []:
        text = str(raw or "").strip()
        if not text:
            continue
        try:
            if "/" in text:
                networks.append(ipaddress.ip_network(text, strict=False))
            else:
                addr = ipaddress.ip_address(text)
                prefix = 32 if addr.version == 4 else 128
                networks.append(ipaddress.ip_network(f"{addr}/{prefix}", strict=False))
        except ValueError as exc:
            raise ValueError(f"{field_name} 含非法地址: {text}") from exc
    return networks


# 只查长度是不够的：`test-secret-api-key-for-ci-minimum-32-chars` 有 41 字符照样通过。
# 这些词一旦作为独立片段出现在密钥里，说明它是从示例/CI 里照抄的，等同于公开值。
# 按分隔符切词后再比对：随机密钥（base64url）基本是一整段，不会因为恰好含 "ci"
# 这类子串被误判——那种误判会让首次启动偶发失败。少于 3 个字母的片段不参与比对，
# 它们太容易在随机密钥的分隔片段里撞上；示例密钥由 test / secret 等词兜住。
_WEAK_SECRET_MARKERS = (
    "test", "example", "changeme", "change-me", "secret", "password",
    "placeholder", "your_", "todo", "demo", "sample", "default", "moegate",
)


def _split_secret_words(value: str) -> set:
    return {part for part in re.split(r"[^a-z0-9]+", value.lower()) if part}


_WEAK_SECRET_WORDS = frozenset(
    part
    for marker in _WEAK_SECRET_MARKERS
    for part in _split_secret_words(marker)
    if len(part) >= 3
)


def _validate_production_secret(name: str, value: Optional[str]) -> None:
    secret = str(value or "")
    if len(secret) < 32:
        raise ValueError(f"生产环境 {name} 长度不足 32 字符，请使用安全随机生成的密钥")

    for marker in sorted(_split_secret_words(secret) & _WEAK_SECRET_WORDS):
        raise ValueError(
            f"生产环境 {name} 含有示例/测试用特征词（{marker}），"
            "疑似沿用默认值，请用 `python -c \"import secrets;print(secrets.token_urlsafe(32))\"` 重新生成"
        )

    # 全是同一个字符、或字符种类过少（如 32 个 a）也应拒绝
    if len(set(secret)) < 8:
        raise ValueError(f"生产环境 {name} 字符多样性不足，请使用随机生成的密钥")


@dataclass
class AppConfig:
    """应用配置类，从环境变量加载并在初始化时验证。"""

    # 应用版本
    APP_VERSION: str = PACKAGE_VERSION

    # WebUI 面板开关（关闭后不注册静态路由，仅提供 API）
    ENABLE_WEBUI: bool = _get_bool_env("ENABLE_WEBUI", True)

    # WebUI Basic 认证（两者均配置时启用）
    WEBUI_BASIC_AUTH_USER: Optional[str] = os.getenv("WEBUI_BASIC_AUTH_USER")
    WEBUI_BASIC_AUTH_PASSWORD: Optional[str] = os.getenv("WEBUI_BASIC_AUTH_PASSWORD")

    # Prometheus 指标
    ENABLE_PUBLIC_METRICS: bool = _get_bool_env("ENABLE_PUBLIC_METRICS", False)
    METRICS_TOKEN: Optional[str] = os.getenv("METRICS_TOKEN")

    # 服务
    PORT: int = _get_int_env("API_PORT", 8080)
    # 默认监听所有网卡，供容器内访问；deploy.md 要求配防火墙或反代限制来源
    HOST: str = os.getenv("API_HOST", "0.0.0.0")  # nosec B104
    DEBUG: bool = _get_bool_env("API_DEBUG", False)

    # 容器
    MAX_TIME: int = _get_int_env("MAX_TIME", 3600)
    MAX_CONTAINERS: int = _get_int_env("MAX_CONTAINERS", 30)
    MIN_PORT: int = _get_int_env("MIN_PORT", 20000)
    MAX_PORT: int = _get_int_env("MAX_PORT", 30000)
    MAX_RENEW_TIMES: int = _get_int_env("MAX_RENEW_TIMES", 3)
    MAX_CONTAINER_ENV_KEYS: int = _get_int_env("MAX_CONTAINER_ENV_KEYS", 64)
    MAX_CONTAINER_ENV_VALUE_LEN: int = _get_int_env("MAX_CONTAINER_ENV_VALUE_LEN", 4096)
    CONTAINER_MEMORY_LIMIT: str = os.getenv("CONTAINER_MEMORY_LIMIT", "512m")
    CONTAINER_CPU_LIMIT: Optional[float] = _get_float_env_optional("CONTAINER_CPU_LIMIT")
    CONTAINER_CPU_SHARES: Optional[int] = _get_int_env_optional("CONTAINER_CPU_SHARES")
    IMAGE_SOURCE: Optional[str] = os.getenv("IMAGE_SOURCE")
    ALLOW_BUILD_IMAGE_REUSE: bool = _get_bool_env("ALLOW_BUILD_IMAGE_REUSE", True)
    WEBUI_API_BASE: Optional[str] = os.getenv("WEBUI_API_BASE")
    WEBUI_POLL_INTERVAL_SEC: int = _get_int_env("WEBUI_POLL_INTERVAL_SEC", 30)
    COMPOSE_MANAGED_SUBNET_POOL: str = os.getenv("COMPOSE_MANAGED_SUBNET_POOL", "172.30.0.0/16")
    COMPOSE_MANAGED_SUBNET_PREFIX: int = _get_int_env("COMPOSE_MANAGED_SUBNET_PREFIX", 24)

    # FRP
    ENABLE_FRP: bool = _get_bool_env("ENABLE_FRP", False)
    FRP_SERVER_ADDR: Optional[str] = os.getenv("FRP_SERVER_ADDR")
    FRP_SERVER_PORT: int = _get_int_env("FRP_SERVER_PORT", 7000)
    FRP_ADMIN_IP: str = os.getenv("FRP_ADMIN_IP", "127.0.0.1")
    FRP_ADMIN_PORT: int = _get_int_env("FRP_ADMIN_PORT", 7400)
    FRP_ADMIN_ADDR: str = field(init=False)
    FRP_ADMIN_USER: Optional[str] = os.getenv("FRP_ADMIN_USER")
    FRP_ADMIN_PASSWORD: Optional[str] = os.getenv("FRP_ADMIN_PASSWORD")
    FRP_DOMAIN_SUFFIX: Optional[str] = os.getenv("FRP_DOMAIN_SUFFIX")
    FRP_USE_DOMAIN: bool = _get_bool_env("FRP_USE_DOMAIN", False)
    FRP_VHOST_HTTP_PORT: Optional[int] = _get_int_env_optional("FRP_VHOST_HTTP_PORT", None)
    FRP_LOCAL_IP: str = os.getenv("FRP_LOCAL_IP", "127.0.0.1")

    # 流量取证（为每个靶机拉起共享 netns 的 tcpdump sidecar，pcap 落盘留证）
    ENABLE_TRAFFIC_CAPTURE: bool = _get_bool_env("ENABLE_TRAFFIC_CAPTURE", False)
    # 全局能力打开后，未显式指定 traffic_capture 的容器是否默认抓包（默认不抓）
    TRAFFIC_CAPTURE_DEFAULT: bool = _get_bool_env("TRAFFIC_CAPTURE_DEFAULT", False)
    TRAFFIC_CAPTURE_IMAGE: str = os.getenv("TRAFFIC_CAPTURE_IMAGE", "moegate-tap:latest")
    TRAFFIC_CAPTURE_VOLUME: Optional[str] = os.getenv("TRAFFIC_CAPTURE_VOLUME", "moegate-captures") or None
    TRAFFIC_CAPTURE_HOST_DIR: Optional[str] = os.getenv("TRAFFIC_CAPTURE_HOST_DIR") or None
    TRAFFIC_CAPTURE_DIR: str = os.getenv("TRAFFIC_CAPTURE_DIR", "/data/captures")
    TRAFFIC_CAPTURE_SNAPLEN: int = _get_int_env("TRAFFIC_CAPTURE_SNAPLEN", 0)
    TRAFFIC_CAPTURE_ROTATE_MB: int = _get_int_env("TRAFFIC_CAPTURE_ROTATE_MB", 64)
    TRAFFIC_CAPTURE_MAX_FILES: int = _get_int_env("TRAFFIC_CAPTURE_MAX_FILES", 8)
    TRAFFIC_CAPTURE_FILTER: str = (os.getenv("TRAFFIC_CAPTURE_FILTER") or "").strip()
    TRAFFIC_CAPTURE_RETENTION_HOURS: int = _get_int_env("TRAFFIC_CAPTURE_RETENTION_HOURS", 168)
    TRAFFIC_CAPTURE_MEMORY_LIMIT: str = os.getenv("TRAFFIC_CAPTURE_MEMORY_LIMIT", "128m")
    # 每个 capture_key（单机靶机 / compose 项目下的单个 service）允许占用的 pcap 总量；
    # 0 表示不限制。tcpdump -C/-W 只约束单个进程，多次重启会累积，需要这层总配额。
    TRAFFIC_CAPTURE_QUOTA_MB: int = _get_int_env("TRAFFIC_CAPTURE_QUOTA_MB", 1024)

    # 安全
    API_KEY: Optional[str] = os.getenv("API_KEY")
    ENABLE_API_SESSION_COOKIE: bool = _get_bool_env("ENABLE_API_SESSION_COOKIE", True)
    API_SESSION_COOKIE_NAME: str = os.getenv("API_SESSION_COOKIE_NAME", "moegate_session")
    API_SESSION_TTL_SEC: int = _get_int_env("API_SESSION_TTL_SEC", 86400)
    API_SESSION_COOKIE_SECURE: bool = _get_bool_env("API_SESSION_COOKIE_SECURE", False)
    API_SESSION_COOKIE_SAMESITE: str = os.getenv("API_SESSION_COOKIE_SAMESITE", "Lax")
    API_SESSION_SECRET: Optional[str] = os.getenv("API_SESSION_SECRET")
    ENABLE_API_CSRF: bool = _get_bool_env("ENABLE_API_CSRF", True)
    API_CSRF_COOKIE_NAME: str = os.getenv("API_CSRF_COOKIE_NAME", "moegate_csrf")
    API_CSRF_HEADER_NAME: str = os.getenv("API_CSRF_HEADER_NAME", "X-CSRF-Token")
    ALLOWED_BASE_DIR: Optional[str] = os.getenv("ALLOWED_BASE_DIR")
    RUNTIME_STORE_PERSIST: bool = _get_bool_env("RUNTIME_STORE_PERSIST", True)

    # 限流 / 超时
    RATE_LIMIT_PER_MIN: int = _get_int_env("RATE_LIMIT_PER_MIN", 60)
    AUTH_FAILURE_LIMIT_PER_MIN: int = _get_int_env("AUTH_FAILURE_LIMIT_PER_MIN", 10)
    REQUEST_TIMEOUT: int = _get_int_env("REQUEST_TIMEOUT", 30)
    RATE_LIMIT_MAX_TRACKED_KEYS: int = _get_int_env("RATE_LIMIT_MAX_TRACKED_KEYS", 10000)
    RATE_LIMIT_GC_INTERVAL_SECONDS: int = _get_int_env("RATE_LIMIT_GC_INTERVAL_SECONDS", 30)

    # SSE（流式构建日志）
    SSE_MAX_LOG_LINE_LENGTH: int = _get_int_env("SSE_MAX_LOG_LINE_LENGTH", 2000)
    SSE_MAX_LOG_EVENTS: int = _get_int_env("SSE_MAX_LOG_EVENTS", 2000)
    # 同时允许的流式连接数（日志跟随 / 镜像拉取 / 流式创建）
    SSE_MAX_CONCURRENT_STREAMS: int = _get_int_env("SSE_MAX_CONCURRENT_STREAMS", 8)

    # 反向代理 / CORS
    TRUST_PROXY_HEADERS: bool = _get_bool_env("TRUST_PROXY_HEADERS", False)
    TRUSTED_PROXY_IPS: list = field(default_factory=lambda: _get_csv_env("TRUSTED_PROXY_IPS"))
    API_ALLOWED_IPS: list = field(default_factory=lambda: _get_csv_env("API_ALLOWED_IPS"))
    CORS_ALLOWED_ORIGINS: list = field(default_factory=lambda: _get_csv_env("CORS_ALLOWED_ORIGINS"))

    # 运行态 API 是否禁止超过 .env 启动值的配额（MAX_CONTAINERS / MAX_RENEW_TIMES）
    LOCK_RUNTIME_QUOTA_TO_BOOT: bool = _get_bool_env("LOCK_RUNTIME_QUOTA_TO_BOOT", True)

    # 告警 Webhook
    ALERT_WEBHOOK_URL: Optional[str] = os.getenv("ALERT_WEBHOOK_URL")
    ALERT_WEBHOOK_TIMEOUT: int = _get_int_env("ALERT_WEBHOOK_TIMEOUT", 5)
    # 启用的告警类别（container_health / system_resource / container_lifecycle）
    ALERT_ENABLED_CATEGORIES: list = field(default_factory=_resolve_alert_enabled_categories)
    # 磁盘占用阈值，0 表示关闭巡检
    ALERT_DISK_PERCENT: int = _get_int_env("ALERT_DISK_PERCENT", 85)
    ALERT_DISK_WATCH_INTERVAL_SEC: int = _get_int_env("ALERT_DISK_WATCH_INTERVAL_SEC", 300)

    # 日志
    LOG_LEVEL: Optional[str] = os.getenv("LOG_LEVEL")
    LOG_FORMAT: str = os.getenv("LOG_FORMAT", "text").strip().lower()
    LOG_FILE: Optional[str] = os.getenv("LOG_FILE")
    LOG_MAX_SIZE: str = os.getenv("LOG_MAX_SIZE", "10MB")
    LOG_BACKUP_COUNT: int = _get_int_env("LOG_BACKUP_COUNT", 5)
    # 审计日志独立落盘（可选）。留空时与普通日志共用输出；
    # 配置后 moegate.audit 只写该文件、不再混入应用日志，便于单独保全与留存。
    AUDIT_LOG_FILE: Optional[str] = os.getenv("AUDIT_LOG_FILE") or None

    # 关闭时是否销毁所有受管容器（生产环境建议关闭）
    SHUTDOWN_DESTROY_CONTAINERS: bool = _get_bool_env("SHUTDOWN_DESTROY_CONTAINERS", False)

    # 容器到期 reconcile 扫描间隔（秒）
    EXPIRE_RECONCILE_INTERVAL_SEC: int = _get_int_env("EXPIRE_RECONCILE_INTERVAL_SEC", 60)

    # Docker
    DISABLE_DOCKER_CREDENTIALS: bool = _get_bool_env("DISABLE_DOCKER_CREDENTIALS", False)

    # Compose 启动策略：ctf（默认，允许 privileged 等）| strict（生产加固，拒绝高危配置）
    COMPOSE_POLICY: str = os.getenv("COMPOSE_POLICY", "ctf").strip().lower() or "ctf"

    # Compose 不支持字段的处理：warn（记录/API 提示）| error（拒绝启动）
    COMPOSE_UNSUPPORTED: str = os.getenv("COMPOSE_UNSUPPORTED", "warn").strip().lower() or "warn"

    # Compose depends_on 后等待依赖进入 running 的秒数；0 关闭（仅保留启动顺序）
    COMPOSE_DEPENDENCY_WAIT_SEC: int = _get_int_env("COMPOSE_DEPENDENCY_WAIT_SEC", 20)

    # 多实例共享 ALLOWED_BASE_DIR 时，通过文件锁协调容器名额预留
    ENABLE_SHARED_QUOTA: bool = _get_bool_env("ENABLE_SHARED_QUOTA", True)

    # 调用者身份签名密钥；留空则不做归属隔离
    MOEGATE_NODE_SECRET: Optional[str] = os.getenv("MOEGATE_NODE_SECRET")
    MOEGATE_REQUIRE_IDENTITY: bool = _get_bool_env("MOEGATE_REQUIRE_IDENTITY", True)
    MOEGATE_ENFORCE_OWNERSHIP: bool = _get_bool_env("MOEGATE_ENFORCE_OWNERSHIP", True)

    # 由 __post_init__ 解析，供 middleware/ip 使用
    TRUSTED_PROXY_NETWORKS: List[object] = field(default_factory=list, init=False, repr=False)
    API_ALLOWED_NETWORKS: List[object] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self):
        # 端口范围
        if self.MIN_PORT >= self.MAX_PORT:
            raise ValueError("MIN_PORT 必须小于 MAX_PORT")
        if self.MIN_PORT < 1024:
            raise ValueError("MIN_PORT 应该大于等于 1024（避免使用系统保留端口）")
        if self.MAX_PORT > 65535:
            raise ValueError("MAX_PORT 不能超过 65535")

        # 容器数量
        if self.MAX_CONTAINERS <= 0:
            raise ValueError("MAX_CONTAINERS 必须大于 0")
        if self.MAX_CONTAINERS > 1000:
            raise ValueError("MAX_CONTAINERS 不应超过 1000（建议值）")

        # 时间
        if self.MAX_TIME <= 0:
            raise ValueError("MAX_TIME 必须大于 0")
        if self.MAX_TIME > 86400 * 7:
            raise ValueError("MAX_TIME 不应超过 7 天")

        if self.MAX_RENEW_TIMES < 0:
            raise ValueError("MAX_RENEW_TIMES 不能为负数")

        if self.MAX_CONTAINER_ENV_KEYS <= 0:
            raise ValueError("MAX_CONTAINER_ENV_KEYS 必须大于 0")
        if self.MAX_CONTAINER_ENV_VALUE_LEN <= 0:
            raise ValueError("MAX_CONTAINER_ENV_VALUE_LEN 必须大于 0")

        if self.AUTH_FAILURE_LIMIT_PER_MIN <= 0:
            raise ValueError("AUTH_FAILURE_LIMIT_PER_MIN 必须大于 0")

        if self.WEBUI_POLL_INTERVAL_SEC <= 0:
            raise ValueError("WEBUI_POLL_INTERVAL_SEC 必须大于 0")

        try:
            compose_pool = ipaddress.ip_network(self.COMPOSE_MANAGED_SUBNET_POOL, strict=False)
        except ValueError:
            raise ValueError("COMPOSE_MANAGED_SUBNET_POOL 必须是合法的 IPv4 CIDR 网段")
        if compose_pool.version != 4:
            raise ValueError("COMPOSE_MANAGED_SUBNET_POOL 目前仅支持 IPv4 网段")
        self.COMPOSE_MANAGED_SUBNET_POOL = str(compose_pool)

        if self.COMPOSE_MANAGED_SUBNET_PREFIX < compose_pool.prefixlen:
            raise ValueError("COMPOSE_MANAGED_SUBNET_PREFIX 不能小于 COMPOSE_MANAGED_SUBNET_POOL 的前缀长度")
        if self.COMPOSE_MANAGED_SUBNET_PREFIX > 30:
            raise ValueError("COMPOSE_MANAGED_SUBNET_PREFIX 不能大于 30")

        port_range = self.MAX_PORT - self.MIN_PORT
        if port_range < self.MAX_CONTAINERS:
            raise ValueError(
                f"端口范围 ({port_range}) 小于最大容器数 ({self.MAX_CONTAINERS})，可能导致端口不足"
            )

        # API 认证
        if not self.API_KEY or self.API_KEY == "your_secret_api_key":
            raise ValueError("必须配置有效的 API_KEY，且不能使用默认占位值")

        if self.ENABLE_API_SESSION_COOKIE:
            if not self.API_SESSION_SECRET or self.API_SESSION_SECRET == self.API_KEY:
                raise ValueError(
                    "启用 Cookie Session 时必须配置独立的 API_SESSION_SECRET，"
                    "且不能与 API_KEY 相同"
                )

        if not str(self.API_CSRF_COOKIE_NAME or "").strip():
            raise ValueError("API_CSRF_COOKIE_NAME 不能为空")
        if not str(self.API_CSRF_HEADER_NAME or "").strip():
            raise ValueError("API_CSRF_HEADER_NAME 不能为空")

        # 路径白名单
        if not self.ALLOWED_BASE_DIR:
            raise ValueError("必须配置 ALLOWED_BASE_DIR 以限制容器构建路径")
        # 相对路径按源码根解释时不能污染原值：Windows 上 `os.path.isabs('/live/base')`
        # 是 False（盘符相对），拼出来会变成 `<src>/E:/.../live/base`。默认值
        # `/data/containers` 在 Windows 上会踩到这个坑，容器内跑 docker-compose
        # 更是必然踩到（compose 会把 `/live` 转成 `E:/.../live` 再传进来）。
        raw_base_dir = str(self.ALLOWED_BASE_DIR).strip()
        if _is_absolute_base_dir(raw_base_dir):
            self.ALLOWED_BASE_DIR = os.path.normpath(raw_base_dir)
        else:
            src_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
            self.ALLOWED_BASE_DIR = os.path.abspath(os.path.join(src_root, raw_base_dir))
        if not os.path.isdir(self.ALLOWED_BASE_DIR):
            raise ValueError(f"ALLOWED_BASE_DIR 不存在或不是目录: {self.ALLOWED_BASE_DIR}")
        persist_credentials_to_base_dir(self.ALLOWED_BASE_DIR)

        # FRP
        if self.ENABLE_FRP:
            if not self.FRP_SERVER_ADDR:
                raise ValueError("启用FRP时必须配置 FRP_SERVER_ADDR")
            if self.FRP_USE_DOMAIN and not self.FRP_DOMAIN_SUFFIX:
                raise ValueError("使用域名访问时必须配置 FRP_DOMAIN_SUFFIX")

        # 流量取证
        if self.TRAFFIC_CAPTURE_HOST_DIR is not None:
            host_dir = str(self.TRAFFIC_CAPTURE_HOST_DIR).strip()
            if host_dir and not os.path.isabs(host_dir):
                raise ValueError("TRAFFIC_CAPTURE_HOST_DIR 必须是宿主机上的绝对路径")
            self.TRAFFIC_CAPTURE_HOST_DIR = host_dir or None
        if not str(self.TRAFFIC_CAPTURE_DIR or "").strip():
            raise ValueError("TRAFFIC_CAPTURE_DIR 不能为空")
        if self.TRAFFIC_CAPTURE_SNAPLEN < 0:
            raise ValueError("TRAFFIC_CAPTURE_SNAPLEN 不能为负数（0 表示抓取完整报文）")
        if self.TRAFFIC_CAPTURE_SNAPLEN > 262144:
            raise ValueError("TRAFFIC_CAPTURE_SNAPLEN 不能超过 262144（tcpdump 上限）")
        if self.TRAFFIC_CAPTURE_ROTATE_MB <= 0:
            raise ValueError("TRAFFIC_CAPTURE_ROTATE_MB 必须大于 0")
        if self.TRAFFIC_CAPTURE_MAX_FILES < 1:
            raise ValueError("TRAFFIC_CAPTURE_MAX_FILES 必须大于等于 1")
        if self.TRAFFIC_CAPTURE_RETENTION_HOURS < 0:
            raise ValueError("TRAFFIC_CAPTURE_RETENTION_HOURS 不能为负数（0 表示不自动清理）")
        if self.TRAFFIC_CAPTURE_QUOTA_MB < 0:
            raise ValueError("TRAFFIC_CAPTURE_QUOTA_MB 不能为负数（0 表示不限制单靶机总量）")
        if self.ENABLE_TRAFFIC_CAPTURE and not (self.TRAFFIC_CAPTURE_VOLUME or self.TRAFFIC_CAPTURE_HOST_DIR):
            raise ValueError(
                "启用流量取证时必须配置 TRAFFIC_CAPTURE_VOLUME（Docker 卷）"
                "或 TRAFFIC_CAPTURE_HOST_DIR（宿主机绝对路径）"
            )

        # 规范化域名后缀：允许填写 ".example.com" 或 "example.com"，内部统一存为 "example.com"
        if self.FRP_DOMAIN_SUFFIX is not None:
            suffix = str(self.FRP_DOMAIN_SUFFIX).strip()
            if not suffix:
                self.FRP_DOMAIN_SUFFIX = None
            else:
                # 拒绝带协议/路径的输入，避免误配置
                lowered = suffix.lower()
                if lowered.startswith("http://") or lowered.startswith("https://") or "/" in suffix:
                    raise ValueError("FRP_DOMAIN_SUFFIX 仅允许填写域名后缀，如 example.com（不包含协议/路径）")
                # 去掉前导点与尾部点
                suffix = suffix.lstrip(".").rstrip(".")
                self.FRP_DOMAIN_SUFFIX = suffix or None
        self.FRP_ADMIN_ADDR = f"http://{self.FRP_ADMIN_IP}:{self.FRP_ADMIN_PORT}"

        # CPU
        if self.CONTAINER_CPU_LIMIT is not None and self.CONTAINER_CPU_LIMIT <= 0:
            raise ValueError("CONTAINER_CPU_LIMIT 必须大于 0")
        if self.CONTAINER_CPU_SHARES is not None and self.CONTAINER_CPU_SHARES < 0:
            raise ValueError("CONTAINER_CPU_SHARES 不能为负数")

        # 限流 / 超时
        if self.RATE_LIMIT_PER_MIN <= 0:
            raise ValueError("RATE_LIMIT_PER_MIN 必须大于 0")
        if self.REQUEST_TIMEOUT <= 0:
            raise ValueError("REQUEST_TIMEOUT 必须大于 0")
        if self.RATE_LIMIT_MAX_TRACKED_KEYS <= 0:
            raise ValueError("RATE_LIMIT_MAX_TRACKED_KEYS 必须大于 0")
        if self.RATE_LIMIT_GC_INTERVAL_SECONDS <= 0:
            raise ValueError("RATE_LIMIT_GC_INTERVAL_SECONDS 必须大于 0")
        if self.SSE_MAX_LOG_LINE_LENGTH <= 0:
            raise ValueError("SSE_MAX_LOG_LINE_LENGTH 必须大于 0")
        if self.SSE_MAX_LOG_EVENTS <= 0:
            raise ValueError("SSE_MAX_LOG_EVENTS 必须大于 0")
        if self.SSE_MAX_CONCURRENT_STREAMS <= 0:
            raise ValueError("SSE_MAX_CONCURRENT_STREAMS 必须大于 0")

        self.RATE_LIMIT_BACKEND = "memory"
        if not 0 <= self.ALERT_DISK_PERCENT <= 99:
            raise ValueError("ALERT_DISK_PERCENT 必须在 0-99 之间（0 表示关闭）")
        if self.ALERT_DISK_WATCH_INTERVAL_SEC < 30:
            raise ValueError("ALERT_DISK_WATCH_INTERVAL_SEC 不能小于 30 秒")
        if self.ALERT_WEBHOOK_TIMEOUT <= 0:
            raise ValueError("ALERT_WEBHOOK_TIMEOUT 必须大于 0")
        known_alert_categories = set(_ALERT_CATEGORY_ORDER)
        self.ALERT_ENABLED_CATEGORIES = [
            cid for cid in _ALERT_CATEGORY_ORDER
            if cid in {
                str(item).strip()
                for item in (self.ALERT_ENABLED_CATEGORIES or [])
                if str(item or "").strip() in known_alert_categories
            }
        ]

        self.TRUSTED_PROXY_NETWORKS = parse_ip_networks(self.TRUSTED_PROXY_IPS, "TRUSTED_PROXY_IPS")
        self.API_ALLOWED_NETWORKS = parse_ip_networks(self.API_ALLOWED_IPS, "API_ALLOWED_IPS")

        if not self.DEBUG:
            if self.ENABLE_PUBLIC_METRICS and not str(self.METRICS_TOKEN or "").strip():
                raise ValueError(
                    "生产环境启用 ENABLE_PUBLIC_METRICS 时必须配置 METRICS_TOKEN"
                )
            if self.TRUST_PROXY_HEADERS and not self.TRUSTED_PROXY_IPS:
                raise ValueError(
                    "生产环境启用 TRUST_PROXY_HEADERS 时必须配置 TRUSTED_PROXY_IPS"
                )
            _validate_production_secret("API_KEY", self.API_KEY)
            if self.ENABLE_API_SESSION_COOKIE:
                _validate_production_secret("API_SESSION_SECRET", self.API_SESSION_SECRET)
            node_secret = str(self.MOEGATE_NODE_SECRET or "").strip()
            if node_secret:
                _validate_production_secret("MOEGATE_NODE_SECRET", node_secret)
        self.MOEGATE_NODE_SECRET = str(self.MOEGATE_NODE_SECRET or "").strip() or None

        if self.EXPIRE_RECONCILE_INTERVAL_SEC <= 0:
            raise ValueError("EXPIRE_RECONCILE_INTERVAL_SEC 必须大于 0")

        if self.LOG_FORMAT not in ("text", "json"):
            raise ValueError("LOG_FORMAT 仅支持 text 或 json")

        # 静默回退会带来真实风险：LOG_MAX_SIZE 写错可能变成 10 字节或 0（关掉轮转），
        # LOG_BACKUP_COUNT=0 会在轮转时直接截断当前文件、不留任何审计历史。
        if not re.fullmatch(r"\d+\s*[KMGT]?I?B?", str(self.LOG_MAX_SIZE or "").strip(), re.IGNORECASE):
            raise ValueError("LOG_MAX_SIZE 格式非法，示例：10MB / 1GB / 512KB")
        if int(self.LOG_BACKUP_COUNT or 0) < 1 or int(self.LOG_BACKUP_COUNT or 0) > 100:
            raise ValueError("LOG_BACKUP_COUNT 必须在 1..100 之间")

        if self.COMPOSE_POLICY not in ("ctf", "strict"):
            raise ValueError("COMPOSE_POLICY 仅支持 ctf 或 strict")

        if self.COMPOSE_UNSUPPORTED not in ("warn", "error"):
            raise ValueError("COMPOSE_UNSUPPORTED 仅支持 warn 或 error")

        if self.COMPOSE_DEPENDENCY_WAIT_SEC < 0:
            raise ValueError("COMPOSE_DEPENDENCY_WAIT_SEC 不能为负数")
        if self.COMPOSE_DEPENDENCY_WAIT_SEC > 300:
            raise ValueError("COMPOSE_DEPENDENCY_WAIT_SEC 不应超过 300 秒")

        self._log_production_warnings()

    def refresh_api_allowed_networks(self) -> None:
        ips = [str(item).strip() for item in (self.API_ALLOWED_IPS or []) if str(item).strip()]
        self.API_ALLOWED_IPS = ips
        self.API_ALLOWED_NETWORKS = parse_ip_networks(ips, "API_ALLOWED_IPS")

    def _log_production_warnings(self) -> None:
        """非调试模式下提示常见生产误配（L3–L5）。"""
        if self.DEBUG:
            return
        if self.TRUST_PROXY_HEADERS:
            if self.TRUSTED_PROXY_IPS:
                logger.warning(
                    "TRUST_PROXY_HEADERS 已启用：仅当直连来源 IP 属于 TRUSTED_PROXY_IPS 时"
                    "才读取 X-Forwarded-For / X-Real-IP"
                )
            else:
                logger.warning(
                    "TRUST_PROXY_HEADERS 已启用但未配置 TRUSTED_PROXY_IPS："
                    "将忽略代理头并使用 request.remote_addr（调试模式允许）"
                )
        # 检测到全零监听后主动告警，本身不是绑定动作
        if self.HOST in ("0.0.0.0", "::"):  # nosec B104
            logger.warning(
                "API_HOST=%s：服务监听所有网卡，请配合防火墙限制 %s 端口访问",
                self.HOST,
                self.PORT,
            )
        if self.ENABLE_API_SESSION_COOKIE and not self.API_SESSION_COOKIE_SECURE:
            logger.warning(
                "API_SESSION_COOKIE_SECURE=false：HTTPS 生产环境应设为 true，"
                "否则 Session Cookie 可能经明文 HTTP 传输"
            )


try:
    # dataclass 字段默认值在类定义时已冻结；bootstrap 写入的 env 需显式传入
    config = AppConfig(
        API_KEY=os.getenv("API_KEY"),
        API_SESSION_SECRET=os.getenv("API_SESSION_SECRET"),
        WEBUI_BASIC_AUTH_USER=os.getenv("WEBUI_BASIC_AUTH_USER"),
        WEBUI_BASIC_AUTH_PASSWORD=os.getenv("WEBUI_BASIC_AUTH_PASSWORD"),
    )
    logger.info("配置加载成功")
except ValueError as e:
    logger.error("配置验证失败: %s", e)
    raise
except Exception as e:
    logger.exception("配置加载失败: %s", e)
    raise
