"""后端批量创建：进程内任务表，断线后仍可查进度。"""

from __future__ import annotations

import logging
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Dict

from core import metrics
from core.exceptions import ValidationError
from services.container.lifecycle import start_container

logger = logging.getLogger(__name__)

_MAX_BATCH = 20
_TASK_TTL_SEC = 3600
_TASK_MAX = 200
_TERMINAL = frozenset({"success", "failed", "cancelled"})

_lock = threading.Lock()
_tasks: Dict[str, Dict[str, Any]] = {}
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="moegate-batch")


def _now_iso() -> str:
    return datetime.now().isoformat()


def _touch(task: Dict[str, Any]) -> None:
    task["_touch"] = time.time()


def _public_view(task: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "job_id": task["job_id"],
        "status": task["status"],
        "total": task["total"],
        "done": task["done"],
        "succeeded": task["succeeded"],
        "failed": task["failed"],
        "cancelled": bool(task.get("cancel_requested")),
        "submitted_at": task.get("submitted_at"),
        "finished_at": task.get("finished_at"),
        "results": list(task.get("results") or []),
        "error": task.get("error"),
    }


def _require_task(job_id: str) -> Dict[str, Any]:
    task = _tasks.get(str(job_id or "").strip())
    if not task:
        raise ValidationError("批量任务不存在或已过期")
    return task


def _gc_tasks(now: float) -> None:
    stale = [
        key
        for key, task in _tasks.items()
        if task.get("status") in _TERMINAL and now - float(task.get("_touch", now)) > _TASK_TTL_SEC
    ]
    for key in stale:
        _tasks.pop(key, None)
    while len(_tasks) > _TASK_MAX:
        oldest = min(_tasks.items(), key=lambda item: float(item[1].get("_touch", 0)))
        _tasks.pop(oldest[0], None)


def _finish(task: Dict[str, Any], status: str, error: str | None = None) -> None:
    task["status"] = status
    if error:
        task["error"] = error
    task["finished_at"] = _now_iso()
    _touch(task)


def get_batch_job(job_id: str) -> Dict[str, Any]:
    with _lock:
        return _public_view(_require_task(job_id))


def cancel_batch_job(job_id: str) -> Dict[str, Any]:
    with _lock:
        task = _require_task(job_id)
        if task["status"] in {"pending", "running"}:
            task["cancel_requested"] = True
            _touch(task)
        return _public_view(task)


def submit_batch_create(data: Dict[str, Any], app_config=None) -> Dict[str, Any]:
    """提交批量创建；``count`` 为台数，其余字段透传给单次创建。"""
    if not isinstance(data, dict):
        raise ValidationError("请求体必须为对象")

    try:
        count = int(data.get("count"))
    except (TypeError, ValueError) as exc:
        raise ValidationError("count 必须为正整数") from exc
    if count < 1 or count > _MAX_BATCH:
        raise ValidationError(f"count 须在 1-{_MAX_BATCH} 之间")

    template = {key: value for key, value in data.items() if key != "count"}
    if not template.get("image") and not template.get("path"):
        raise ValidationError("批量创建须提供 image 或 path")

    job_id = secrets.token_hex(8)
    task = {
        "job_id": job_id,
        "status": "pending",
        "total": count,
        "done": 0,
        "succeeded": 0,
        "failed": 0,
        "cancel_requested": False,
        "submitted_at": _now_iso(),
        "finished_at": None,
        "results": [],
        "error": None,
        "_touch": time.time(),
        "_template": template,
        "_app_config": app_config,
    }
    with _lock:
        _gc_tasks(time.time())
        _tasks[job_id] = task

    metrics.inc("moegate_batch_create_jobs_total")
    _executor.submit(_run_batch_job, job_id)
    return _public_view(task)


def _first_container(result: Any) -> Dict[str, Any]:
    if isinstance(result, list):
        first = result[0] if result else None
        return first if isinstance(first, dict) else {}
    return result if isinstance(result, dict) else {}


def _run_batch_job(job_id: str) -> None:
    with _lock:
        task = _tasks.get(job_id)
        if not task:
            return
        task["status"] = "running"
        _touch(task)
        template = dict(task.get("_template") or {})
        app_config = task.get("_app_config")
        total = int(task["total"])

    consecutive_failures = 0
    for index in range(1, total + 1):
        with _lock:
            task = _tasks.get(job_id)
            if not task:
                return
            if task.get("cancel_requested"):
                _finish(task, "cancelled")
                return

        entry: Dict[str, Any] = {"index": index, "ok": False}
        try:
            first = _first_container(start_container(dict(template), app_config=app_config))
            entry.update({
                "ok": True,
                "container_id": first.get("container_id"),
                "container_name": first.get("container_name"),
                "connection": first.get("connection"),
            })
            consecutive_failures = 0
        except Exception as exc:
            entry["error"] = str(getattr(exc, "message", None) or exc)
            consecutive_failures += 1
            logger.warning("批量创建第 %s 台失败: %s", index, entry["error"])

        with _lock:
            task = _tasks.get(job_id)
            if not task:
                return
            task["results"].append(entry)
            task["done"] = len(task["results"])
            task["succeeded" if entry["ok"] else "failed"] += 1
            _touch(task)
            if consecutive_failures >= 2:
                _finish(task, "failed", "连续两次失败，已停止剩余任务")
                return

    with _lock:
        task = _tasks.get(job_id)
        if not task:
            return
        if task["failed"]:
            _finish(task, "failed", task.get("error") or f"{task['failed']} 台创建失败")
        else:
            _finish(task, "success")
