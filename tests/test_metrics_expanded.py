"""Prometheus 指标扩面。"""

from core import metrics
from core.metrics import render_prometheus_metrics


def test_render_includes_operational_gauges(monkeypatch):
    metrics.reset_for_tests()
    metrics.inc("moegate_container_create_total", result="success")
    metrics.observe("moegate_container_create_seconds", 1.25, source="image")

    monkeypatch.setattr("core.metrics._managed_container_gauges", lambda: (3, 2, 1))
    monkeypatch.setattr("core.metrics._frp_proxy_count", lambda: 4)
    monkeypatch.setattr("core.metrics._traffic_tap_count", lambda: 1)
    monkeypatch.setattr("core.sse_helpers.active_stream_count", lambda: 2)

    text = render_prometheus_metrics().get_data(as_text=True)
    assert "moegate_managed_containers 3" in text
    assert "moegate_orphan_containers 1" in text
    assert "moegate_sse_streams_active 2" in text
    assert "moegate_frp_proxies 4" in text
    assert "moegate_traffic_taps_running 1" in text
    assert 'moegate_container_create_total{result="success"} 1' in text
    assert "moegate_container_create_seconds_sum" in text
