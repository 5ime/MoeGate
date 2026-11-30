import logging
import os
import re
import time
import uuid

from flask import Flask, g, request
from flask_cors import CORS
from werkzeug.exceptions import HTTPException
from werkzeug.utils import safe_join

from config import config
from core.exceptions import ContainerServiceError
from core.logging import configure_logging
from core.responses import error
from routes import api_bp
from utils.static_assets import verify_static_build_info
from utils.static_cache import send_static

logger = logging.getLogger(__name__)
access_logger = logging.getLogger("moegate.access")

# 客户端可控的 X-Request-Id 只允许这些字符（其余一律丢弃）
_UNSAFE_REQUEST_ID_CHARS = re.compile(r"[^A-Za-z0-9._-]")

_ALLOWED_STATIC_EXT = frozenset({
    '.html', '.css', '.js', '.map', '.json', '.png', '.jpg', '.jpeg',
    '.gif', '.svg', '.ico', '.webp', '.woff', '.woff2', '.ttf', '.webmanifest',
})


def should_start_background_workers() -> bool:
    if not config.DEBUG:
        return True
    return os.environ.get("WERKZEUG_RUN_MAIN") == "true"


def resolve_web_static_dir() -> str:
    src_dir = os.path.dirname(__file__)
    static_dir = os.path.join(src_dir, 'static')
    if os.path.exists(os.path.join(static_dir, 'index.html')):
        logger.info("使用静态目录: %s", static_dir)
    else:
        logger.warning("静态目录缺少 index.html: %s", static_dir)
    return static_dir


def create_app():
    """创建Flask应用实例"""
    static_dir = None
    if getattr(config, "ENABLE_WEBUI", True):
        static_dir = resolve_web_static_dir()
        verify_static_build_info(static_dir)
    # 静态资源统一走 _register_static_routes + utils.static_cache：
    # Flask 内建 static 路由会抢在 catch-all 之前返回，且不带我们的预压缩/缓存策略。
    app = Flask(__name__, static_folder=None)

    _configure_cors(app)
    configure_logging()
    from services import runtime_store
    restored = runtime_store.restore_persisted()
    if restored:
        logger.info("已恢复 %d 项运行态配置", len(restored))
    _register_request_id_hook(app)
    _register_health_route(app)
    _register_metrics_route(app)
    _register_webui_auth_hook(app)
    _register_event_handlers()
    app.register_blueprint(api_bp)
    _register_error_handlers(app)
    _warn_traffic_capture_layout()
    if static_dir:
        _register_static_routes(app, static_dir)
    else:
        logger.info("WebUI 已禁用（ENABLE_WEBUI=False），仅提供 API")

    if should_start_background_workers():
        from utils.container_manager import get_container_manager
        from utils.notify import start_disk_watch
        manager = get_container_manager()
        manager.reconcile_managed_containers()
        manager.start_reconcile_worker()
        start_disk_watch()
    else:
        logger.debug("跳过后台 worker 启动（Werkzeug reloader 父进程）")

    _warn_on_multi_worker()
    return app


def _parse_worker_args(argv):
    """从 argv 里取 `-w N` / `--workers N` / `--workers=N`。"""
    workers = 0
    for index, item in enumerate(argv):
        text = str(item or "").strip()
        match = re.fullmatch(r"--workers=(\d+)", text)
        if match:
            workers = max(workers, int(match.group(1)))
            continue
        if text in ("-w", "--workers") and index + 1 < len(argv):
            following = str(argv[index + 1] or "").strip()
            if following.isdigit():
                workers = max(workers, int(following))
    return workers


def _detect_worker_count() -> int:
    candidates = [
        os.environ.get("WEB_CONCURRENCY"),
        os.environ.get("GUNICORN_CMD_ARGS"),
    ]
    workers = 1
    for value in candidates:
        if not value:
            continue
        text = str(value).strip()
        if text.isdigit():
            workers = max(workers, int(text))
            continue
        match = re.search(r"(?:--workers|-w)[ =](\d+)", text)
        if match:
            workers = max(workers, int(match.group(1)))
    if os.name == "posix" and workers <= 1:
        # gunicorn 的 worker 进程读不到 master 的启动参数，只能看父进程 cmdline。
        try:
            with open(f"/proc/{os.getppid()}/cmdline", "rb") as handle:
                argv = handle.read().decode("utf-8", "ignore").split("\x00")
            workers = max(workers, _parse_worker_args(argv))
        except OSError:
            pass
    return workers


def _warn_on_multi_worker():
    """限流、登录票、端口预留、会话吊销都是进程内状态，多 worker 会失效。"""
    workers = _detect_worker_count()
    if workers > 1:
        logger.warning(
            "检测到 %s 个 worker：MoeGate 的限流计数、一次性登录票、端口预留与会话吊销"
            "都是进程内状态，只能单 worker 运行，否则会出现登录票随机失效、并发创建撞端口。",
            workers,
        )



def _warn_traffic_capture_layout():
    """取证目录布局自检。

    sidecar 抓得到、MoeGate 读不到，是这套功能最难自查的故障（UI 只会显示"0 个文件"），
    启动时就把配置层面的原因讲清楚。
    """
    try:
        from services.container import tap
    except Exception as exc:  # pragma: no cover - 导入失败不该拖垮启动
        logger.debug("跳过取证目录自检: %s", exc)
        return
    try:
        if not tap.is_enabled() or tap.capture_root().is_dir():
            return
    except Exception as exc:  # pragma: no cover
        logger.debug("取证目录自检失败: %s", exc)
        return
    logger.warning(
        "流量取证已启用，但 MoeGate 读不到取证根目录 %s（storage=%s）："
        "卷模式下 MoeGate 必须与 sidecar 挂载同一个卷，裸机部署请改用 TRAFFIC_CAPTURE_HOST_DIR",
        tap.capture_root(),
        tap.capture_mode(),
    )


def _register_request_id_hook(app):
    @app.before_request
    def assign_request_id():
        # 请求头完全由客户端控制，且会被写进日志和响应头。
        # 这里只保留安全字符集，杜绝 CRLF 注入（日志伪造 / 响应头拆分）。
        incoming = request.headers.get("X-Request-Id")
        candidate = _UNSAFE_REQUEST_ID_CHARS.sub("", (incoming or "").strip())[:64]
        g.request_id = candidate or str(uuid.uuid4())[:8]
        g.start_time = time.perf_counter()

    @app.after_request
    def attach_request_id(response):
        request_id = getattr(g, "request_id", None)
        if request_id:
            response.headers["X-Request-Id"] = request_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if not config.DEBUG:
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                "script-src 'self'; connect-src 'self'",
            )
        _log_access(response, request_id)
        return response


def _log_access(response, request_id):
    """生产环境也保留逐请求访问日志。

    这是取证/审计的下限：没有 method/path/status/来源 IP，事后无法回答
    「谁在什么时候下载了哪个 pcap」。健康检查与静态资源单独排除，避免刷屏。
    """
    path = str(getattr(request, "path", "") or "")
    if path in ("/healthz", "/favicon.ico") or path.startswith("/static/"):
        return
    try:
        from middleware.ip import get_client_ip

        client_ip = get_client_ip()
    except Exception:
        client_ip = "unknown"
    started = getattr(g, "start_time", None)
    duration_ms = (time.perf_counter() - started) * 1000.0 if started else -1.0
    access_logger.info(
        "API access | ip=%s | request_id=%s | method=%s | path=%s | status=%s | duration_ms=%.1f",
        client_ip,
        request_id or "-",
        request.method,
        path,
        getattr(response, "status_code", "-"),
        duration_ms,
    )


def _register_health_route(app):
    from infra.docker import ensure_client

    @app.route("/healthz", methods=["GET"])
    def healthz():
        """公开探活端点（无需 API Key）；仅返回状态码，避免泄露组件细节。"""
        try:
            client = ensure_client()
            if client:
                client.ping()
                return "", 200
        except Exception:
            pass
        return "", 503


def _register_metrics_route(app):
    from core.metrics import render_prometheus_metrics
    from middleware.metrics_auth import check_metrics_access, metrics_endpoint_enabled

    if not metrics_endpoint_enabled():
        return

    @app.route("/metrics", methods=["GET"])
    def public_metrics():
        denied = check_metrics_access()
        if denied is not None:
            return denied
        return render_prometheus_metrics()

    logger.info("已启用 /metrics 端点（public=%s, token=%s）", config.ENABLE_PUBLIC_METRICS, bool(config.METRICS_TOKEN))


def _register_webui_auth_hook(app):
    from middleware.webui_auth import check_webui_basic_auth, webui_auth_enabled

    if not webui_auth_enabled():
        return

    @app.before_request
    def enforce_webui_basic_auth():
        denied = check_webui_basic_auth()
        if denied is not None:
            return denied

    logger.info("已启用 WebUI Basic 认证（用户: %s）", config.WEBUI_BASIC_AUTH_USER)


def _configure_cors(app):
    allowed_origins = list(config.CORS_ALLOWED_ORIGINS or [])
    if config.DEBUG and not allowed_origins:
        allowed_origins = [
            "http://127.0.0.1:5173",
            "http://localhost:5173",
        ]

    if allowed_origins:
        CORS(app, resources={
            r"/api/v1/*": {
                "origins": allowed_origins,
                "methods": ["GET", "POST", "PUT", "PATCH", "DELETE"],
                "allow_headers": [
                    "Content-Type",
                    "Authorization",
                    "X-API-Key",
                    "X-CSRF-Token",
                    "X-Metrics-Token",
                ],
                "supports_credentials": True,
            }
        })
        logger.info("已启用 CORS 白名单: %s", allowed_origins)
    elif config.DEBUG:
        logger.warning("调试模式未配置 CORS_ALLOWED_ORIGINS，仅允许本地 Vite 开发源")
    else:
        logger.warning("生产模式未配置 CORS_ALLOWED_ORIGINS，默认不放开浏览器跨域访问")


def _register_static_routes(app, static_dir):
    @app.route('/')
    def index():
        return send_static(static_dir, 'index.html')

    @app.route('/<path:path>')
    def serve_static(path):
        if path.startswith('api/'):
            return error("接口不存在", 404)
        if path.startswith('static/'):
            relative_path = path[7:]
            # 使用 werkzeug 的 safe_join 防止路径穿越/反斜杠/编码绕过
            if safe_join(static_dir, relative_path) is None:
                return error("非法路径", 400)
            ext = os.path.splitext(relative_path)[1].lower()
            if not ext or ext not in _ALLOWED_STATIC_EXT:
                return error("静态资源不存在", 404)
            return send_static(static_dir, relative_path)
        return send_static(static_dir, 'index.html')


def _register_error_handlers(app):
    # 统一的 HTTP 错误文案：未单独注册的状态码（如 401/403）也必须返回 JSON，
    # 否则会落到通用 Exception 分支被误报成 500。
    http_messages = {
        400: "请求参数错误",
        401: "未授权",
        403: "禁止访问",
        404: "接口不存在",
        405: "请求方法不允许",
        408: "请求超时",
        413: "请求体过大",
        415: "不支持的媒体类型",
        429: "请求过于频繁，请稍后再试",
    }

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc):
        # API 与指标端点统一返回 JSON；页面/静态资源保留框架默认行为
        if not (request.path.startswith("/api/") or request.path == "/metrics"):
            return exc
        message = http_messages.get(exc.code) or exc.description or "请求失败"
        return error(message, exc.code)

    @app.errorhandler(500)
    def internal_error(e):
        logger.exception("服务器内部错误")
        return error("服务器内部错误", 500)

    @app.errorhandler(503)
    def service_unavailable(e):
        return error("服务暂时不可用", 503)

    @app.errorhandler(ContainerServiceError)
    def handle_container_error(exc):
        logger.warning("容器服务错误: %s (code: %d)", exc.message, exc.code)
        return error(exc.message, exc.code)

    @app.errorhandler(Exception)
    def handle_generic_error(exc):
        logger.exception("未处理的异常")
        return error("服务器内部错误", 500)


def _register_event_handlers():
    from core.events import get_event_bus
    from utils.container_manager import get_container_manager
    from utils.destroy import destroy_container

    manager = get_container_manager()
    manager.register_destroy_callback(destroy_container)
    logger.info("容器自动销毁回调已注册")

    if config.ENABLE_FRP:
        from services.frp.event_handler import handle_container_created
        get_event_bus().subscribe('container.created', handle_container_created)


app = create_app()

if __name__ == "__main__":
    from core.shutdown import graceful_shutdown, setup_signal_handlers

    setup_signal_handlers()
    logger.info("启动服务器 - Host: %s, Port: %s, Debug: %s", config.HOST, config.PORT, config.DEBUG)
    logger.info("配置信息 - 最大容器数: %s, FRP启用: %s", config.MAX_CONTAINERS, config.ENABLE_FRP)

    if config.DEBUG:
        logger.warning("当前运行在调试模式，不适合生产环境")

    try:
        app.run(debug=config.DEBUG, host=config.HOST, port=config.PORT, threaded=True)
    except KeyboardInterrupt:
        logger.info("收到键盘中断信号")
        graceful_shutdown()
    except Exception:
        logger.exception("应用启动失败")
        graceful_shutdown()
        raise
