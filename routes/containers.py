"""容器管理路由"""
import logging

from flask import Blueprint, Response, g, request, send_file

from config import config
from core.exceptions import ValidationError
from core.responses import error
from core.route_helpers import handle_service_call
from core.sse_helpers import guarded_stream, iter_sse_events, try_acquire_stream_slot
from middleware import (
    get_client_ip,
    log_request,
    rate_limit,
    require_api_key,
    validate_json,
)
from middleware.identity import current as current_identity
from services.container import (
    get_compose_project_destroy_status,
    get_compose_project_detail,
    get_container_detail,
    get_container_logs,
    get_container_stats,
    get_destroy_status,
    iter_container_logs,
    list_containers,
    normalize_max_lines,
    renew_any,
    renew_compose_project,
    renew_task,
    restart_any,
    restart_compose_project,
    restart_container,
    start_container,
    start_container_streaming,
    stop_any,
    stop_compose_project,
    stop_container,
)

bp = Blueprint("containers", __name__, url_prefix="/api/v1")
logger = logging.getLogger(__name__)

_SSE_INTERNAL_ERROR_MSG = "流式操作失败，请稍后重试"


def _creation_meta() -> dict:
    """创建元信息：归属只认服务端验过的身份，客户端自称的 user 仅作展示。"""
    identity = current_identity()
    declared_user = request.headers.get("X-User-Id") or request.headers.get("X-Operator-Id")
    return {
        "request_id": getattr(g, "request_id", None),
        "source_ip": get_client_ip(),
        "created_by": identity.user if identity.scoped else declared_user,
        # owner 为空时不写标签（老部署语义保持）
        "owner": identity.label_value if identity.scoped else None,
    }


def _parse_delete_image_flag() -> bool:
    raw = str(request.args.get("delete_image") or "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


@bp.route("/containers", methods=["POST"])
@require_api_key
@validate_json()
@log_request("创建容器")
@rate_limit(max_per_min=30)
def create_container():
    """创建容器。"""
    dto = dict(g.json or {})
    dto["_meta"] = _creation_meta()
    return handle_service_call(start_container, "容器创建成功", 200, dto, app_config=config)


@bp.route("/containers/stream", methods=["POST"])
@require_api_key
@validate_json()
@log_request("创建容器(流式)")
@rate_limit(max_per_min=30)
def create_container_stream():
    """创建容器（SSE 流式输出构建日志）。"""
    dto = dict(g.json or {})
    dto["_meta"] = _creation_meta()
    max_events = int(getattr(config, "SSE_MAX_LOG_EVENTS", 2000) or 2000)
    max_line_len = int(getattr(config, "SSE_MAX_LOG_LINE_LENGTH", 2000) or 2000)

    if not try_acquire_stream_slot():
        response = error("并发流式连接过多，请稍后重试", 429)
        response.headers["Retry-After"] = "10"
        return response

    def generate():
        yield from guarded_stream(
            iter_sse_events(
                start_container_streaming(dto, app_config=config),
                max_events=max_events,
                max_line_len=max_line_len,
                internal_error_msg=_SSE_INTERNAL_ERROR_MSG,
                logger=logger,
            )
        )

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@bp.route("/containers", methods=["GET"])
@require_api_key
@log_request("获取容器列表")
@rate_limit(max_per_min=60)
def get_containers():
    """获取容器列表。"""
    return handle_service_call(list_containers, "获取容器列表成功")


@bp.route("/containers/batch", methods=["POST"])
@require_api_key
@validate_json()
@log_request("批量创建容器")
@rate_limit(max_per_min=10)
def create_containers_batch():
    """提交后端批量创建任务。"""
    from services.container.batch import submit_batch_create

    dto = dict(g.json or {})
    dto["_meta"] = _creation_meta()
    return handle_service_call(
        lambda: submit_batch_create(dto, app_config=config),
        "批量创建任务已提交",
        202,
    )


@bp.route("/containers/batch/<job_id>", methods=["GET"])
@require_api_key
@log_request("查询批量创建任务")
@rate_limit(max_per_min=60)
def get_containers_batch_job(job_id: str):
    from services.container.batch import get_batch_job

    return handle_service_call(lambda: get_batch_job(job_id), "获取批量任务成功")


@bp.route("/containers/batch/<job_id>/cancel", methods=["POST"])
@require_api_key
@log_request("取消批量创建任务")
@rate_limit(max_per_min=20)
def cancel_containers_batch_job(job_id: str):
    from services.container.batch import cancel_batch_job

    return handle_service_call(lambda: cancel_batch_job(job_id), "已请求取消批量任务")


@bp.route("/containers/orphans", methods=["GET"])
@require_api_key
@log_request("列出孤儿靶机")
@rate_limit(max_per_min=30)
def get_orphan_containers():
    """列出无归属受管容器（管理员）。"""
    from services.container.orphans import list_orphans

    return handle_service_call(list_orphans, "获取孤儿靶机列表成功")


@bp.route("/containers/orphans", methods=["DELETE"])
@require_api_key
@log_request("强制清理孤儿靶机")
@rate_limit(max_per_min=10)
def destroy_orphan_containers():
    """强制异步销毁孤儿靶机（管理员）。"""
    from services.container.orphans import destroy_orphans

    try:
        limit = int(request.args.get("limit") or 50)
    except (TypeError, ValueError):
        limit = 50
    return handle_service_call(
        lambda: destroy_orphans(delete_image=_parse_delete_image_flag(), limit=limit),
        "孤儿靶机清理任务已提交",
        202,
    )


@bp.route("/containers/orphans/<container_id>/claim", methods=["POST"])
@require_api_key
@log_request("认领孤儿靶机")
@rate_limit(max_per_min=30)
def claim_orphan_container(container_id: str):
    """认领无归属靶机；scoped 调用方只能认领给自己。"""
    from services.container.orphans import claim_orphan

    body = request.get_json(silent=True) or {}
    owner = body.get("owner") if isinstance(body, dict) else None
    return handle_service_call(
        lambda: claim_orphan(container_id, owner=owner),
        "孤儿靶机认领成功",
    )


@bp.route("/containers/<container_id>", methods=["GET"])
@require_api_key
@log_request("获取容器详情")
@rate_limit(max_per_min=60)
def get_container(container_id: str):
    """获取容器详情。"""
    verbose = str(request.args.get("verbose", "")).strip().lower() in {"1", "true", "yes", "on"}
    dto = {"container_id": container_id, "verbose": verbose}
    return handle_service_call(
        lambda payload: get_container_detail(payload["container_id"], verbose=payload["verbose"]),
        "获取容器详情成功",
        200,
        dto
    )


@bp.route("/containers/<container_id>/stats", methods=["GET"])
@require_api_key
@log_request("获取容器资源占用")
@rate_limit(max_per_min=120)
def get_container_stats_route(container_id: str):
    """一次性采样容器 CPU/内存/网络占用（约 1 秒，前端按需调用）。"""
    return handle_service_call(
        lambda payload: get_container_stats(payload["container_id"]),
        "获取容器资源占用成功",
        200,
        {"container_id": container_id},
    )


@bp.route("/containers/project/<compose_project_id>", methods=["GET"])
@require_api_key
@log_request("获取Compose项目详情")
@rate_limit(max_per_min=60)
def get_compose_project(compose_project_id: str):
    """获取 Compose 项目详情。"""
    verbose = str(request.args.get("verbose", "")).strip().lower() in {"1", "true", "yes", "on"}
    dto = {"compose_project_id": compose_project_id, "verbose": verbose}
    return handle_service_call(
        lambda payload: get_compose_project_detail(
            payload["compose_project_id"],
            verbose=payload["verbose"],
        ),
        "获取Compose项目详情成功",
        200,
        dto,
    )


@bp.route("/containers/<container_id>", methods=["PATCH"])
@require_api_key
@log_request("重启容器")
@rate_limit(max_per_min=30)
def update_container(container_id: str):
    """重启容器。"""
    dto = {"container_id": container_id}
    return handle_service_call(restart_container, "容器重启成功", 200, dto)


@bp.route("/containers/<container_id>", methods=["DELETE"])
@require_api_key
@log_request("删除容器")
@rate_limit(max_per_min=30)
def delete_container(container_id: str):
    """删除容器（异步任务，返回 202）。

    Query:
        delete_image: true/false，删除容器后尝试清理本地镜像（无其他受管容器引用时）。
    """
    dto = {"container_id": container_id, "delete_image": _parse_delete_image_flag()}
    return handle_service_call(stop_container, "容器删除任务已提交", 202, dto)


@bp.route("/containers/project/<compose_project_id>", methods=["DELETE"])
@require_api_key
@log_request("删除Compose项目")
@rate_limit(max_per_min=30)
def delete_compose_project(compose_project_id: str):
    """删除 Compose 项目（停止并删除项目下全部容器）。"""
    dto = {
        "compose_project_id": compose_project_id,
        "delete_image": _parse_delete_image_flag(),
    }
    return handle_service_call(stop_compose_project, "Compose项目删除任务已提交", 202, dto)


@bp.route("/containers/destroy/<entity_id>", methods=["DELETE"])
@require_api_key
@log_request("删除实体(自动识别容器/项目)")
@rate_limit(max_per_min=30)
def delete_any(entity_id: str):
    """统一删除入口：自动识别是 Compose 项目还是单容器（异步任务，返回 202）。"""
    dto = {"id": entity_id, "delete_image": _parse_delete_image_flag()}
    return handle_service_call(stop_any, "删除任务已提交", 202, dto)


@bp.route("/containers/restart/<entity_id>", methods=["PATCH"])
@require_api_key
@log_request("重启实体(自动识别容器/项目)")
@rate_limit(max_per_min=30)
def restart_any_route(entity_id: str):
    """统一重启入口：自动识别是 Compose 项目还是单容器。"""
    dto = {"id": entity_id}
    return handle_service_call(restart_any, "重启成功", 200, dto)


@bp.route("/containers/renew/<entity_id>", methods=["POST"])
@require_api_key
@log_request("续期实体(自动识别容器/项目)")
@rate_limit(max_per_min=30)
def renew_any_route(entity_id: str):
    """统一续期入口：自动识别是 Compose 项目还是单容器。"""
    dto = {"id": entity_id}
    return handle_service_call(renew_any, "续期成功", 200, dto, app_config=config)


@bp.route("/containers/<container_id>/destroy-status", methods=["GET"])
@require_api_key
@log_request("获取容器删除任务状态")
@rate_limit(max_per_min=60)
def get_container_destroy_status(container_id: str):
    """获取容器删除任务状态。"""
    dto = {"container_id": container_id}
    return handle_service_call(get_destroy_status, "获取容器删除任务状态成功", 200, dto)


@bp.route("/containers/project/<compose_project_id>/destroy-status", methods=["GET"])
@require_api_key
@log_request("获取Compose项目删除任务状态")
@rate_limit(max_per_min=60)
def get_compose_project_destroy_status_route(compose_project_id: str):
    """获取 Compose 项目删除任务状态。"""
    dto = {"compose_project_id": compose_project_id}
    return handle_service_call(get_compose_project_destroy_status, "获取Compose项目删除任务状态成功", 200, dto)


@bp.route("/containers/project/<compose_project_id>", methods=["PATCH"])
@require_api_key
@log_request("重启Compose项目")
@rate_limit(max_per_min=30)
def update_compose_project(compose_project_id: str):
    """重启 Compose 项目（重启项目下全部容器）。"""
    dto = {"compose_project_id": compose_project_id}
    return handle_service_call(restart_compose_project, "Compose项目重启成功", 200, dto)


@bp.route("/containers/project/<compose_project_id>/renew", methods=["POST"])
@require_api_key
@log_request("续期Compose项目")
@rate_limit(max_per_min=30)
def renew_compose_project_route(compose_project_id: str):
    """续期 Compose 项目（续期项目下全部容器）。"""
    dto = {"compose_project_id": compose_project_id}
    return handle_service_call(renew_compose_project, "Compose项目续期成功", 200, dto, app_config=config)


@bp.route("/containers/<container_id>/renew", methods=["POST"])
@require_api_key
@log_request("续期容器")
@rate_limit(max_per_min=30)
def renew_container(container_id: str):
    """续期容器。"""
    dto = {"container_id": container_id}
    return handle_service_call(renew_task, "容器续期成功", 200, dto, app_config=config)



@bp.route("/containers/<container_id>/logs", methods=["GET"])
@require_api_key
@log_request("获取容器日志")
@rate_limit(max_per_min=60)
def get_container_logs_route(container_id: str):
    """读取容器日志（stdout + stderr）。

    查询参数：`tail`（默认 200，上限 5000）、`since`（Unix 秒级时间戳）、`timestamps`。
    """
    return handle_service_call(
        get_container_logs,
        "获取容器日志成功",
        200,
        container_id,
        tail=request.args.get("tail"),
        since=request.args.get("since"),
        timestamps=request.args.get("timestamps"),
    )


@bp.route("/containers/<container_id>/logs/stream", methods=["GET"])
@require_api_key
@log_request("跟随容器日志")
@rate_limit(max_per_min=20)
def stream_container_logs(container_id: str):
    """跟随容器日志（SSE 流式）。

    查询参数：`tail`（先补多少行存量，默认 100）、`timestamps`、
    `max_seconds`（跟随时长上限，默认 300，上限 3600）、`max_lines`（本次最多推多少行）。
    """
    max_line_len = int(getattr(config, "SSE_MAX_LOG_LINE_LENGTH", 2000) or 2000)
    # 参数必须在请求上下文内取好：生成器是延迟执行的，届时 request 已不可用
    tail_arg = request.args.get("tail") or 100
    since_arg = request.args.get("since")
    timestamps_arg = request.args.get("timestamps")
    max_seconds_arg = request.args.get("max_seconds")
    max_lines_arg = request.args.get("max_lines")
    # 事件上限跟本次请求的 max_lines 对齐：SSE_MAX_LOG_EVENTS 默认 2000，
    # 若直接沿用会在 max_lines（默认 5000）生效前就触发 429 终止事件
    try:
        max_events = normalize_max_lines(max_lines_arg) + 1
    except ValidationError as exc:
        return error(exc.message, 400)

    if not try_acquire_stream_slot():
        response = error("并发流式连接过多，请稍后重试", 429)
        response.headers["Retry-After"] = "10"
        return response

    def generate():
        yield from guarded_stream(
            iter_sse_events(
                iter_container_logs(
                    container_id,
                    tail=tail_arg,
                    since=since_arg,
                    timestamps=timestamps_arg,
                    max_seconds=max_seconds_arg,
                    max_lines=max_lines_arg,
                ),
                max_events=max_events,
                max_line_len=max_line_len,
                internal_error_msg=_SSE_INTERNAL_ERROR_MSG,
                logger=logger,
            )
        )

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@bp.route("/containers/<container_id>/traffic", methods=["GET"])
@require_api_key
@log_request("获取容器流量取证状态")
@rate_limit(max_per_min=60)
def get_container_traffic(container_id: str):
    """查看取证 sidecar 状态与已落盘 pcap 列表。"""
    from services.container.tap import get_capture_status

    return handle_service_call(get_capture_status, "获取流量取证信息成功", 200, container_id)


@bp.route("/containers/<container_id>/traffic/summary", methods=["GET"])
@require_api_key
@log_request("生成容器流量取证摘要")
@rate_limit(max_per_min=20)
def get_container_traffic_summary(container_id: str):
    """基于 pcap 生成取证摘要（HTTP 明文、客户端画像、自动化特征）。"""
    from services.container.tap import get_capture_summary

    try:
        max_packets = int(request.args.get("max_packets", 50000))
    except (TypeError, ValueError):
        max_packets = 50000
    try:
        max_http = int(request.args.get("max_http", 200))
    except (TypeError, ValueError):
        max_http = 200

    max_packets = min(max(max_packets, 1000), 500000)
    max_http = min(max(max_http, 0), 2000)

    return handle_service_call(
        get_capture_summary,
        "生成流量取证摘要成功",
        200,
        container_id,
        max_packets,
        max_http,
    )


@bp.route("/containers/<container_id>/traffic/start", methods=["POST"])
@require_api_key
@log_request("开启容器流量取证")
@rate_limit(max_per_min=30)
def start_container_traffic(container_id: str):
    """手动开启取证（默认在容器创建时自动开启）。"""
    from services.container.tap import start_capture

    return handle_service_call(start_capture, "流量取证已开启", 200, container_id)


@bp.route("/containers/<container_id>/traffic/stop", methods=["POST"])
@require_api_key
@log_request("停止容器流量取证")
@rate_limit(max_per_min=30)
def stop_container_traffic(container_id: str):
    """停止取证 sidecar，已抓取的 pcap 保留。"""
    from services.container.tap import stop_capture

    return handle_service_call(stop_capture, "流量取证已停止", 200, container_id)


@bp.route("/containers/<container_id>/traffic/<path:filename>", methods=["GET"])
@require_api_key
@log_request("下载容器流量 pcap")
@rate_limit(max_per_min=30)
def download_container_traffic(container_id: str, filename: str):
    """下载指定 pcap 文件。"""
    from services.container.tap import resolve_capture_file

    path = resolve_capture_file(container_id, filename)
    if path is None:
        return error("流量文件不存在", 404)
    return send_file(
        str(path),
        mimetype="application/vnd.tcpdump.pcap",
        as_attachment=True,
        download_name=path.name,
    )
