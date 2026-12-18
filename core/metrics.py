"""Prometheus 指标：进程内计数 + 运行态 gauge。"""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from typing import Dict, Optional, Tuple

from flask import Response

from config import config
from infra.docker import ensure_client

_lock = threading.Lock()
# key: (metric_name, frozenset(label_items))
_counters: Dict[Tuple[str, frozenset], float] = defaultdict(float)
_hist_sum: Dict[Tuple[str, frozenset], float] = defaultdict(float)
_hist_count: Dict[Tuple[str, frozenset], float] = defaultdict(float)


def _key(name: str, labels: Optional[Dict[str, str]] = None) -> Tuple[str, frozenset]:
    items = frozenset((str(k), str(v)) for k, v in (labels or {}).items())
    return name, items


def inc(name: str, amount: float = 1.0, **labels: str) -> None:
    """累加计数器。"""
    with _lock:
        _counters[_key(name, labels)] += float(amount)


def observe(name: str, value: float, **labels: str) -> None:
    """记录观测值（导出为 _sum / _count，便于算平均耗时）。"""
    key = _key(name, labels)
    with _lock:
        _hist_sum[key] += float(value)
        _hist_count[key] += 1.0


class timed:
    """``with timed("moegate_create_seconds"): ...`` 记录耗时（秒）。"""

    def __init__(self, name: str, **labels: str):
        self.name = name
        self.labels = labels
        self._started = 0.0

    def __enter__(self):
        self._started = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):
        observe(self.name, time.perf_counter() - self._started, **self.labels)
        return False


def reset_for_tests() -> None:
    with _lock:
        _counters.clear()
        _hist_sum.clear()
        _hist_count.clear()


def _format_labels(items: frozenset) -> str:
    if not items:
        return ""
    parts = [f'{k}="{v}"' for k, v in sorted(items)]
    return "{" + ",".join(parts) + "}"


def _append_gauge(lines: list, name: str, help_text: str, value: float, labels: Optional[Dict[str, str]] = None) -> None:
    lines.append(f"# HELP {name} {help_text}")
    lines.append(f"# TYPE {name} gauge")
    lines.append(f"{name}{_format_labels(frozenset((labels or {}).items()))} {value}")


def _append_counter_family(lines: list, name: str, help_text: str) -> None:
    lines.append(f"# HELP {name} {help_text}")
    lines.append(f"# TYPE {name} counter")
    with _lock:
        entries = [(labels, value) for (metric, labels), value in _counters.items() if metric == name]
    if not entries:
        lines.append(f"{name} 0")
        return
    for labels, value in sorted(entries, key=lambda item: sorted(item[0])):
        lines.append(f"{name}{_format_labels(labels)} {value}")


def _append_summary_family(lines: list, name: str, help_text: str) -> None:
    lines.append(f"# HELP {name} {help_text}")
    lines.append(f"# TYPE {name} summary")
    with _lock:
        keys = {labels for (metric, labels) in _hist_sum if metric == name}
        keys |= {labels for (metric, labels) in _hist_count if metric == name}
        snapshot = {
            labels: (_hist_sum.get((name, labels), 0.0), _hist_count.get((name, labels), 0.0))
            for labels in keys
        }
    if not snapshot:
        lines.append(f"{name}_sum 0")
        lines.append(f"{name}_count 0")
        return
    for labels in sorted(snapshot.keys(), key=lambda item: sorted(item)):
        total, count = snapshot[labels]
        suffix = _format_labels(labels)
        lines.append(f"{name}_sum{suffix} {total}")
        lines.append(f"{name}_count{suffix} {count}")


def _managed_container_gauges() -> Tuple[int, int, int]:
    """返回 (managed_total, managed_running, orphan_total)。"""
    try:
        client = ensure_client()
        if not client:
            return 0, 0, 0
        containers = client.containers.list(
            all=True,
            filters={"label": "moegate.managed=true"},
            ignore_removed=True,
        )
        from utils.ownership_store import resolve_owner

        total = len(containers)
        running = 0
        orphans = 0
        for item in containers:
            if str(getattr(item, "status", "") or "").lower() == "running":
                running += 1
            labels = ((getattr(item, "attrs", None) or {}).get("Config") or {}).get("Labels") or {}
            if not resolve_owner(item.id, labels.get("moegate.owner")):
                orphans += 1
        return total, running, orphans
    except Exception:
        return 0, 0, 0


def _frp_proxy_count() -> int:
    if not getattr(config, "ENABLE_FRP", False):
        return 0
    try:
        from services.frp.parser import list_proxies

        return len(list_proxies() or [])
    except Exception:
        return 0


def _traffic_tap_count() -> int:
    if not getattr(config, "ENABLE_TRAFFIC_CAPTURE", False):
        return 0
    try:
        client = ensure_client()
        if not client:
            return 0
        from services.container.tap import TAP_LABEL

        taps = client.containers.list(
            filters={"label": f"{TAP_LABEL}=true", "status": "running"},
            ignore_removed=True,
        )
        return len(taps)
    except Exception:
        return 0


def render_prometheus_metrics() -> Response:
    """生成 Prometheus 文本格式指标响应。"""
    alert_webhook_enabled = 1 if config.ALERT_WEBHOOK_URL else 0

    docker_running = 0
    docker_total = 0
    try:
        client = ensure_client()
        if client:
            info = client.info()
            docker_running = int(info.get("ContainersRunning", 0) or 0)
            docker_total = int(info.get("Containers", 0) or 0)
    except Exception:
        pass

    managed_total, managed_running, orphan_total = _managed_container_gauges()

    try:
        from core.sse_helpers import active_stream_count

        sse_active = int(active_stream_count())
    except Exception:
        sse_active = 0
    sse_max = max(1, int(getattr(config, "SSE_MAX_CONCURRENT_STREAMS", 8) or 8))

    lines: list = [
        "# HELP moegate_alert_webhook_enabled Whether alert webhook is configured",
        "# TYPE moegate_alert_webhook_enabled gauge",
        f"moegate_alert_webhook_enabled {alert_webhook_enabled}",
        "# HELP moegate_docker_containers_total Docker containers total",
        "# TYPE moegate_docker_containers_total gauge",
        f"moegate_docker_containers_total {docker_total}",
        "# HELP moegate_docker_containers_running Docker containers running",
        "# TYPE moegate_docker_containers_running gauge",
        f"moegate_docker_containers_running {docker_running}",
    ]

    _append_gauge(lines, "moegate_managed_containers", "MoeGate managed containers", managed_total)
    _append_gauge(lines, "moegate_managed_containers_running", "Running managed containers", managed_running)
    _append_gauge(lines, "moegate_orphan_containers", "Managed containers without owner", orphan_total)
    _append_gauge(lines, "moegate_sse_streams_active", "Active SSE streams", sse_active)
    _append_gauge(lines, "moegate_sse_streams_max", "SSE concurrent stream limit", sse_max)
    _append_gauge(
        lines,
        "moegate_frp_enabled",
        "Whether FRP integration is enabled",
        1 if getattr(config, "ENABLE_FRP", False) else 0,
    )
    _append_gauge(lines, "moegate_frp_proxies", "Configured FRP proxies", _frp_proxy_count())
    _append_gauge(
        lines,
        "moegate_traffic_capture_enabled",
        "Whether traffic capture is enabled",
        1 if getattr(config, "ENABLE_TRAFFIC_CAPTURE", False) else 0,
    )
    _append_gauge(lines, "moegate_traffic_taps_running", "Running traffic-capture sidecars", _traffic_tap_count())

    _append_counter_family(lines, "moegate_container_create_total", "Container create attempts")
    _append_counter_family(lines, "moegate_container_create_failures_total", "Container create failures")
    _append_summary_family(lines, "moegate_container_create_seconds", "Container create duration seconds")
    _append_counter_family(lines, "moegate_container_destroy_total", "Container destroy attempts")
    _append_counter_family(lines, "moegate_container_destroy_failures_total", "Container destroy failures")
    _append_summary_family(lines, "moegate_container_destroy_seconds", "Container destroy duration seconds")
    _append_counter_family(lines, "moegate_orphan_claim_total", "Orphan container claims")
    _append_counter_family(lines, "moegate_batch_create_jobs_total", "Batch create jobs submitted")

    return Response("\n".join(lines) + "\n", mimetype="text/plain; version=0.0.4")
