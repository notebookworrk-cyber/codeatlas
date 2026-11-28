"""Change impact analyzer: reverse traversal, levels, cycles, evidence, limits."""

from __future__ import annotations

import shutil
import time
from pathlib import Path


def _scan(client, tmp_path: Path) -> str:  # type: ignore[no-untyped-def]
    src = Path(__file__).resolve().parent.parent.parent / "fixtures" / "15-impact"
    dest = tmp_path / "15-impact"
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


def _file_id(client, repo_id: str, path: str) -> str:  # type: ignore[no-untyped-def]
    files = client.get(f"/api/repositories/{repo_id}/files", params={"page_size": 500}).json()["items"]
    return next(f["id"] for f in files if f["relative_path"] == path)


def test_impact_levels_and_evidence(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path)
    core = _file_id(client, repo_id, "core.py")
    report = client.post(
        f"/api/repositories/{repo_id}/impact",
        json={"file_ids": [core], "depth": 4},
    ).json()

    assert report["targets"][0]["path"] == "core.py"
    direct = {i["path"] for i in report["direct"]}
    indirect = {i["path"] for i in report["indirect"]}
    related = {i["path"] for i in report["related"]}
    assert isinstance(related, set)
    assert {"a.py", "c.py", "cycle1.py"} <= direct
    assert "b.py" in indirect
    assert "cycle2.py" in indirect  # reachable through cycle1 -> cycle2 reverse traversal

    b = next(i for i in report["indirect"] if i["path"] == "b.py")
    assert b["level"] == "indirect"
    assert b["distance"] == 2
    assert b["evidence_line"] and b["evidence_text"]
    assert "Potentially affected" in b["reason"]
    assert b["paths"] and b["paths"][0][0] == "b.py" and b["paths"][0][-1] == "core.py"

    a = next(i for i in report["direct"] if i["path"] == "a.py")
    assert "from core import X" in a["evidence_text"]

    assert any(u["path"] == "d.py" and u["resolution_status"] == "unresolved" for u in report["unresolved"])
    assert report["cycles"]
    assert any("Static analysis only" in text for text in report["limitations"])
    assert report["truncated"] is False


def test_depth_limits_traversal(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path)
    core = _file_id(client, repo_id, "core.py")
    report = client.post(
        f"/api/repositories/{repo_id}/impact",
        json={"file_ids": [core], "depth": 1, "include_unresolved": False},
    ).json()
    assert {i["path"] for i in report["direct"]} >= {"a.py", "c.py"}
    assert report["indirect"] == []
    assert report["unresolved"] == []


def test_multi_file_targets(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path)
    core = _file_id(client, repo_id, "core.py")
    a = _file_id(client, repo_id, "a.py")
    report = client.post(
        f"/api/repositories/{repo_id}/impact",
        json={"file_ids": [core, a], "depth": 3},
    ).json()
    assert {t["path"] for t in report["targets"]} == {"core.py", "a.py"}
    assert any(i["path"] == "b.py" for i in report["direct"] + report["indirect"])
