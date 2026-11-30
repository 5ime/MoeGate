from config import config
from middleware.rate_limit import _resolve_rate_limit


def test_resolve_rate_limit_uses_config_when_unset(monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MIN", 90)
    assert _resolve_rate_limit(None) == 90


def test_resolve_rate_limit_scales_route_limits(monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MIN", 120)
    assert _resolve_rate_limit(30) == 60
    assert _resolve_rate_limit(60) == 120

    monkeypatch.setattr(config, "RATE_LIMIT_PER_MIN", 30)
    assert _resolve_rate_limit(60) == 30
    assert _resolve_rate_limit(20) == 10
