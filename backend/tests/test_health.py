"""Code health metrics and explainable findings."""

from __future__ import annotations

import shutil
import time
from pathlib import Path


def _scan(client, tmp_path: Path, fixture: str) -> str:  # type: ignore[no-untyped-def]
    src = Path(__file__).resolve().parent.parent.parent / "fixtures" / fixture
    dest = tmp_path / fixture
    shutil.copytree(src, dest)
    repo = client.post("/api/repositories", json={"path": str(dest), "start_scan": False}).json()
    client.post(f"/api/repositories/{repo['id']}/scan", json={"mode": "full"})
    for _ in range(200):
        status = client.get(f"/api/repositories/{repo['id']}/scan-status").json()
        if status["status"] in ("completed", "failed", "cancelled"):
            assert status["status"] == "completed", status
            break
        time.sleep(0.05)
    return repo["id"]


def _report(client, repo_id: str) -> dict:  # type: ignore[no-untyped-def]
    r = client.get(f"/api/repositories/{repo_id}/code-health")
    assert r.status_code == 200
    return r.json()


def test_health_summary(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path, "01-python-basic")
    body = _report(client, repo_id)
    summary = body["summary"]
    assert summary["repository_id"] == repo_id
    assert summary["source_file_count"] >= 3
    assert summary["total_loc"] > 0
    assert summary["function_count"] >= 2
    assert summary["dependency_count"] >= 1
    assert "score" not in summary
    assert any("Cyclomatic complexity" in m for m in body["methodology"])
    assert any(lang["language"] == "python" for lang in body["languages"])


def test_cycles_and_unresolved_findings(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path, "07-circular")
    body = _report(client, repo_id)
    assert body["summary"]["cycle_count"] >= 1
    assert any(f["type"] == "circular_dependency" for f in body["findings"])

    repo_id = _scan(client, tmp_path, "15-impact")
    body = _report(client, repo_id)
    assert body["summary"]["unresolved_imports"] >= 1
    unresolved = [f for f in body["findings"] if f["type"] == "unresolved_import"]
    assert unresolved
    assert any(f["line"] and f["path"] for f in unresolved)


def test_complexity_and_links(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path, "17-complex")
    body = _report(client, repo_id)
    summary = body["summary"]
    assert summary["complex_functions"] >= 1
    complex_findings = [f for f in body["findings"] if f["type"] == "complex_function"]
    assert complex_findings
    f = complex_findings[0]
    assert f["file_id"] and f["path"] == "functions.py" and f["line"] >= 1
    assert f["evidence"] == "complicated"
    assert f["value"] >= 10
    assert summary["average_function_length"] > 0


def test_malformed_file_has_no_fake_metrics(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path, "13-malformed")
    body = _report(client, repo_id)
    assert all(f["path"] != "bad.py" for f in body["findings"] if f["type"] == "complex_function")
