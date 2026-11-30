"""SSE 流式响应辅助（容器创建 / 镜像拉取等共用）。"""
import json
import logging
import threading
from typing import Any, Iterable, Iterator, Tuple, Type

from config import config
from core.exceptions import ContainerServiceError

# gthread 模式下每条长连接都占一个 worker 线程：日志跟随默认 300 秒、镜像拉取
# 可能更久。不设上限时，少量并发跟随就能把 API 线程池吃干净（连登录都排不上）。
_slot_lock = threading.Lock()
_slot_limit = 0
_slot_semaphore = None
_active_streams = 0
# 每条流启动时用的那个 semaphore 必须被记住：并发上限在运行期可被改，
# 改完 `_slot_semaphore_for_limit()` 会换一个新对象，release 到新对象上会抛
# ValueError 被吞掉，旧对象的那个名额就永久丢了。
_slot_local = threading.local()


def _slot_semaphore_for_limit():
    global _slot_limit, _slot_semaphore
    limit = max(1, int(getattr(config, "SSE_MAX_CONCURRENT_STREAMS", 8) or 8))
    with _slot_lock:
        if _slot_semaphore is None or _slot_limit != limit:
            _slot_semaphore = threading.BoundedSemaphore(limit)
            _slot_limit = limit
        return _slot_semaphore


def _lease_stack():
    stack = getattr(_slot_local, "leases", None)
    if stack is None:
        stack = []
        _slot_local.leases = stack
    return stack


def try_acquire_stream_slot() -> bool:
    """非阻塞抢占一个流式连接名额；抢不到由路由返回 429。"""
    global _active_streams
    semaphore = _slot_semaphore_for_limit()
    if not semaphore.acquire(blocking=False):
        return False
    _lease_stack().append(semaphore)
    with _slot_lock:
        _active_streams += 1
    return True


def release_stream_slot() -> None:
    global _active_streams
    leases = _lease_stack()
    semaphore = leases.pop() if leases else None
    with _slot_lock:
        if _active_streams <= 0:
            return
        _active_streams -= 1
    try:
        (semaphore or _slot_semaphore_for_limit()).release()
    except ValueError:
        pass


def active_stream_count() -> int:
    with _slot_lock:
        return _active_streams


def iter_sse_events(
    source: Iterable[Any],
    *,
    max_events: int,
    max_line_len: int,
    internal_error_msg: str,
    logger: logging.Logger,
    result_types: Tuple[Type[Any], ...] = (dict, list),
) -> Iterator[str]:
    """将服务层生成器转为 SSE 事件字符串。"""
    emitted_events = 0
    try:
        for item in source:
            if isinstance(item, result_types):
                yield f"event: result\ndata: {json.dumps(item, ensure_ascii=False)}\n\n"
                emitted_events += 1
            else:
                text = str(item)
                if len(text) > max_line_len:
                    text = f"{text[:max_line_len]}... [truncated]"
                yield f"event: log\ndata: {text}\n\n"
                emitted_events += 1

            if emitted_events >= max_events:
                yield (
                    "event: error\ndata: "
                    + json.dumps(
                        {
                            "msg": f"SSE日志事件超过上限({max_events})，已提前终止",
                            "code": 429,
                        },
                        ensure_ascii=False,
                    )
                    + "\n\n"
                )
                break
    except ContainerServiceError as exc:
        yield f"event: error\ndata: {json.dumps({'msg': exc.message, 'code': exc.code}, ensure_ascii=False)}\n\n"
    except Exception as exc:
        logger.exception("SSE 流式操作失败: %s", exc)
        yield f"event: error\ndata: {json.dumps({'msg': internal_error_msg, 'code': 500}, ensure_ascii=False)}\n\n"


def guarded_stream(source: Iterable[str]) -> Iterator[str]:
    """保证流结束时释放名额（客户端断开、异常、正常结束都会走 finally）。"""
    try:
        yield from source
    finally:
        release_stream_slot()
