"""后端批量创建任务。"""

import time

from services.container import batch


def test_submit_batch_runs_and_records_results(monkeypatch):
    calls = {"n": 0}

    def fake_start(data, app_config=None):
        calls["n"] += 1
        return {
            "container_id": f"c{calls['n']}",
            "container_name": f"n{calls['n']}",
            "connection": {"ports": []},
        }

    monkeypatch.setattr(batch, "start_container", fake_start)
    job = batch.submit_batch_create({"image": "nginx:alpine", "count": 2, "max_time": 60})
    job_id = job["job_id"]

    deadline = time.time() + 3
    snapshot = job
    while time.time() < deadline:
        snapshot = batch.get_batch_job(job_id)
        if snapshot["status"] in {"success", "failed", "cancelled"}:
            break
        time.sleep(0.05)

    assert snapshot["status"] == "success"
    assert snapshot["succeeded"] == 2
    assert snapshot["done"] == 2
    assert calls["n"] == 2


def test_batch_stops_after_two_failures(monkeypatch):
    def always_fail(data, app_config=None):
        raise RuntimeError("boom")

    monkeypatch.setattr(batch, "start_container", always_fail)
    job = batch.submit_batch_create({"image": "bad", "count": 5})
    job_id = job["job_id"]

    deadline = time.time() + 3
    snapshot = job
    while time.time() < deadline:
        snapshot = batch.get_batch_job(job_id)
        if snapshot["status"] in {"success", "failed", "cancelled"}:
            break
        time.sleep(0.05)

    assert snapshot["status"] == "failed"
    assert snapshot["failed"] == 2
    assert "连续两次失败" in (snapshot.get("error") or "")


def test_batch_rejects_invalid_count():
    try:
        batch.submit_batch_create({"image": "nginx", "count": 0})
        assert False, "expected ValidationError"
    except Exception as exc:
        assert "count" in str(exc).lower() or "1-" in str(exc)
