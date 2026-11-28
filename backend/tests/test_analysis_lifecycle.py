"""Incremental analysis, job lifecycle and failure-atomicity tests."""

from __future__ import annotations

import time
from pathlib import Path

import app.analysis.analysis_job_service as jobs
from app.analysis.job_manager import JOB_MANAGER
from fastapi.testclient import TestClient


def _wait(client: TestClient, repo_id: str, timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        last = client.get(f"/api/repositories/{repo_id}/analysis").json()
        if last.get("status") in ("completed", "completed_with_errors", "failed", "cancelled", "interrupted"):
            return last
        time.sleep(0.05)
    return last


def _create(client: TestClient, tmp_path: Path, name: str) -> tuple[str, Path]:
    root = tmp_path / name
    root.mkdir()
    (root / "main.py").write_text("from newmod import value\n\nresult = value\n", encoding="utf-8")
    (root / "other.py").write_text("def stable():\n    return 1\n", encoding="utf-8")
    repo = client.post("/api/repositories", json={"path": str(root), "start_scan": False}).json()
    repo_id = repo["id"]
    scan = client.post(f"/api/repositories/{repo_id}/scan", json={"mode": "full"})
    assert scan.status_code == 202
    for _ in range(300):
        status = client.get(f"/api/repositories/{repo_id}/scan-status").json()
        if status["status"] in ("completed", "failed", "cancelled"):
            assert status["status"] == "completed", status
            break
        time.sleep(0.05)
    return repo_id, root


def _rescan(client: TestClient, repo_id: str) -> dict:
    client.post(f"/api/repositories/{repo_id}/scan", json={"mode": "incremental"})
    for _ in range(300):
        status = client.get(f"/api/repositories/{repo_id}/scan-status").json()
        if status["status"] in ("completed", "failed", "cancelled"):
            assert status["status"] == "completed", status
            return status
        time.sleep(0.05)
    raise AssertionError("scan did not finish")


def test_incremental_resolution_and_unchanged_reuse(client: TestClient, tmp_path: Path) -> None:
    repo_id, root = _create(client, tmp_path, "incremental")
    before = client.get(f"/api/repositories/{repo_id}/symbols").json()
    stable_id = next(s["id"] for s in before if s["name"] == "stable")

    imports = client.get(f"/api/repositories/{repo_id}/imports").json()
    assert imports[0]["resolution_status"] == "unresolved"
    assert client.get(f"/api/repositories/{repo_id}/dependencies").json() == []

    (root / "newmod.py").write_text("value = 42\n", encoding="utf-8")
    # A new file must be indexed before it can participate in resolution.
    _rescan(client, repo_id)
    started = client.post(f"/api/repositories/{repo_id}/analysis", json={"mode": "incremental"})
    assert started.status_code == 202
    status = _wait(client, repo_id)
    assert status["status"] == "completed", status

    imports = client.get(f"/api/repositories/{repo_id}/imports").json()
    assert imports[0]["resolution_status"] == "resolved_local"
    edges = client.get(f"/api/repositories/{repo_id}/dependencies").json()
    assert any(e["target_path"] == "newmod.py" for e in edges)

    after = client.get(f"/api/repositories/{repo_id}/symbols").json()
    assert any(s["id"] == stable_id and s["name"] == "stable" for s in after)
    report = client.get(f"/api/repositories/{repo_id}/analysis/{status['run_id']}").json()["report"]
    # The rescan already parsed the new file, so this analysis-only run reused
    # every file while re-resolving imports against the updated index.
    assert report["parsed_this_run"] == 0
    assert report["unchanged_files"] >= 2

    # A second incremental run with no changes reparses nothing.
    client.post(f"/api/repositories/{repo_id}/analysis", json={"mode": "incremental"})
    status = _wait(client, repo_id)
    report = client.get(f"/api/repositories/{repo_id}/analysis/{status['run_id']}").json()["report"]
    assert report["parsed_this_run"] == 0

    # Deleting a module removes stale edges and marks the import unresolved.
    (root / "newmod.py").unlink()
    _rescan(client, repo_id)
    client.post(f"/api/repositories/{repo_id}/analysis", json={"mode": "incremental"})
    _wait(client, repo_id)
    edges = client.get(f"/api/repositories/{repo_id}/dependencies").json()
    assert all(e["target_path"] != "newmod.py" for e in edges)
    assert client.get(f"/api/repositories/{repo_id}/imports").json()[0]["resolution_status"] == "unresolved"


def test_duplicate_job_and_cancel(client: TestClient, tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    repo_id, _root = _create(client, tmp_path, "jobs")

    def blocked(*args, **kwargs):  # type: ignore[no-untyped-def]
        from app.analysis.analysis_service import AnalysisCancelled

        event = kwargs.get("cancel_event")
        if event is not None and event.wait(timeout=5):
            raise AnalysisCancelled()
        return {"parsed": 0, "failed": 0, "parse_errors": 0}

    monkeypatch.setattr(jobs, "analyze_repository", blocked)
    first = client.post(f"/api/repositories/{repo_id}/analysis", json={"mode": "full"})
    assert first.status_code == 202
    second = client.post(f"/api/repositories/{repo_id}/analysis", json={"mode": "full"})
    assert second.status_code == 409
    assert client.post(f"/api/repositories/{repo_id}/analysis/cancel", json={}).json()["cancelled"] is True
    status = _wait(client, repo_id)
    assert status["status"] == "cancelled", status
    assert JOB_MANAGER.active_job(repo_id) is None


def test_failed_analysis_does_not_replace_previous_edges(client: TestClient, tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    repo_id, root = _create(client, tmp_path, "atomicity")
    (root / "newmod.py").write_text("value = 1\n", encoding="utf-8")
    _rescan(client, repo_id)
    before = client.get(f"/api/repositories/{repo_id}/dependencies").json()
    assert before

    def explode(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise RuntimeError("simulated engine crash")

    monkeypatch.setattr(jobs, "analyze_repository", explode)
    client.post(f"/api/repositories/{repo_id}/analysis", json={"mode": "full"})
    status = _wait(client, repo_id)
    assert status["status"] == "failed"
    assert client.get(f"/api/repositories/{repo_id}/dependencies").json() == before
