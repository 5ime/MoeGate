"""审计事件查询。"""

import json

from config import config
from services.audit_query import query_audit_events


def test_audit_query_without_file(monkeypatch):
    monkeypatch.setattr(config, "AUDIT_LOG_FILE", None)
    result = query_audit_events(limit=10)
    assert result["configured"] is False
    assert result["events"] == []


def test_audit_query_reads_tail(tmp_path, monkeypatch):
    path = tmp_path / "audit.log"
    lines = [
        json.dumps({"msg": "one", "who": "alice"}),
        json.dumps({"msg": "two", "who": "bob"}),
        "plain-text-line",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    monkeypatch.setattr(config, "AUDIT_LOG_FILE", str(path))

    result = query_audit_events(limit=10)
    assert result["configured"] is True
    assert result["total"] == 3
    # 最新在前：末行 plain-text，或倒序后的 JSON 行
    first = result["events"][0]
    assert first.get("message") == "plain-text-line" or first.get("msg") in {"two", "one"}

    filtered = query_audit_events(limit=10, contains="alice")
    assert filtered["total"] == 1
    assert filtered["events"][0]["who"] == "alice"
