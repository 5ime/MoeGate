"""业务事件通知：按告警类别过滤；请求线程只入队，HTTP 在后台发送。"""

from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Any, Dict, List, Optional

from config import config
from utils.alert_categories import category_for_event, normalize_enabled_categories
from utils.alerts import send_alert_message

logger = logging.getLogger(__name__)

_QUEUE_MAX = 200
_queue: "queue.Queue[tuple]" = queue.Queue(maxsize=_QUEUE_MAX)
_worker_lock = threading.Lock()
_worker_started = False
_cooldown_lock = threading.Lock()
_last_sent: Dict[str, float] = {}
_watch_lock = threading.Lock()
_watch_started = False


def _webhook_ready() -> bool:
    return bool(str(getattr(config, "ALERT_WEBHOOK_URL", None) or "").strip())


def _category_enabled(category: Optional[str]) -> bool:
    if not category:
        return False
    enabled = normalize_enabled_categories(getattr(config, "ALERT_ENABLED_CATEGORIES", None))
    return category in enabled


def _worker() -> None:
    while True:
        event_type, payload, options = _queue.get()
        try:
            send_alert_message(event_type, payload, **options)
        except Exception as exc:  # 通知失败不影响业务
            logger.warning("事件通知发送失败 [%s]: %s", event_type, exc)
        finally:
            _queue.task_done()


def _ensure_worker() -> None:
    global _worker_started
    if _worker_started:
        return
    with _worker_lock:
        if _worker_started:
            return
        threading.Thread(target=_worker, name="moegate-notify", daemon=True).start()
        _worker_started = True


def _passes_cooldown(key: str, cooldown_seconds: int) -> bool:
    if cooldown_seconds <= 0:
        return True
    now = time.time()
    with _cooldown_lock:
        last = _last_sent.get(key, 0.0)
        if now - last < cooldown_seconds:
            return False
        _last_sent[key] = now
    return True


def notify(
    event_type: str,
    payload: Dict[str, Any],
    *,
    title: str = "MoeGate 通知",
    template: str = "blue",
    fields: Optional[List[Dict[str, str]]] = None,
    cooldown_key: Optional[str] = None,
    cooldown_seconds: int = 0,
    include_snapshot: bool = False,
) -> bool:
    """异步投递通知；未配置 webhook / 类别未启用 / 队列满时返回 False。"""
    if not _webhook_ready():
        return False
    if not _category_enabled(category_for_event(event_type)):
        return False
    if not _passes_cooldown(cooldown_key or event_type, cooldown_seconds):
        return False

    _ensure_worker()
    try:
        _queue.put_nowait(
            (
                event_type,
                dict(payload or {}),
                {
                    "title": title,
                    "template": template,
                    "fields": fields,
                    "include_snapshot": include_snapshot,
                },
            )
        )
    except queue.Full:
        logger.warning("事件通知队列已满，丢弃: %s", event_type)
        return False
    return True


def notify_container_created(info: Dict[str, Any]) -> bool:
    container_id = str((info or {}).get("container_id") or "").strip()
    if not container_id:
        return False
    name = str((info or {}).get("container_name") or "").strip()
    fields: List[Dict[str, str]] = []
    if name:
        fields.append({"label": "容器名", "value": name})
    ports = (info or {}).get("ports")
    if isinstance(ports, dict) and ports:
        mapping = ", ".join(f"{host}->{inner}" for inner, host in list(ports.items())[:4])
        fields.append({"label": "端口", "value": mapping})
    return notify(
        "container.created",
        {
            "container_id": container_id,
            "container_name": name,
            "message": "新容器已创建",
        },
        title="容器已创建",
        template="green",
        fields=fields,
    )


def notify_container_destroyed(container_id: str, name: str = "", reason: str = "") -> bool:
    cid = str(container_id or "").strip()
    if not cid:
        return False
    return notify(
        "container.destroyed",
        {
            "container_id": cid,
            "container_name": name,
            "message": reason or "容器已销毁",
        },
        title="容器已销毁",
        template="orange",
        fields=[{"label": "容器名", "value": name}] if name else None,
    )


def notify_container_unhealthy(
    container_id: str,
    name: str = "",
    *,
    health: str = "",
    exit_code: Optional[int] = None,
    owner: str = "",
) -> bool:
    """靶机自身故障（healthcheck 失败 / 异常退出）。"""
    cid = str(container_id or "").strip()
    if not cid:
        return False
    details = []
    if health:
        details.append(f"健康检查：{health}")
    if exit_code is not None:
        details.append(f"退出码：{exit_code}")
    fields = [{"label": "容器名", "value": name or cid[:12]}]
    if owner:
        fields.append({"label": "归属", "value": owner})
    return notify(
        "container.unhealthy",
        {
            "container_id": cid,
            "container_name": name,
            "message": "靶机健康检查未通过或已异常退出",
            "details": "；".join(details),
        },
        title="靶机异常",
        template="red",
        fields=fields,
        cooldown_key=f"container.unhealthy:{cid}",
        cooldown_seconds=1800,
    )


def _disk_watch_loop(base_path: str, threshold: int, interval_seconds: int) -> None:
    import psutil

    while True:
        try:
            if _webhook_ready() and _category_enabled("system_resource"):
                usage = psutil.disk_usage(base_path)
                if usage.percent >= threshold:
                    notify(
                        "system.disk_high",
                        {
                            "message": (
                                f"磁盘占用 {usage.percent:.1f}%，"
                                f"已超过阈值 {threshold}%（{base_path}）"
                            ),
                        },
                        title="磁盘空间告警",
                        template="red",
                        fields=[
                            {"label": "占用", "value": f"{usage.percent:.1f}%"},
                            {"label": "路径", "value": base_path},
                        ],
                        cooldown_key="system.disk_high",
                        cooldown_seconds=3600,
                    )
        except Exception as exc:  # 磁盘探测失败不该终止守护线程
            logger.debug("磁盘告警巡检失败: %s", exc)
        time.sleep(interval_seconds)


def start_disk_watch() -> bool:
    """启动磁盘阈值巡检（单进程内只启动一次；阈值为 0 表示关闭）。"""
    global _watch_started
    threshold = int(getattr(config, "ALERT_DISK_PERCENT", 0) or 0)
    if threshold <= 0:
        return False
    with _watch_lock:
        if _watch_started:
            return True
        base_path = str(getattr(config, "ALLOWED_BASE_DIR", "") or "/")
        interval = max(30, int(getattr(config, "ALERT_DISK_WATCH_INTERVAL_SEC", 300) or 300))
        threading.Thread(
            target=_disk_watch_loop,
            args=(base_path, threshold, interval),
            name="moegate-disk-watch",
            daemon=True,
        ).start()
        _watch_started = True
    logger.info("磁盘告警巡检已启动（阈值 %s%%，间隔 %ss）", threshold, interval)
    return True
