"""Architecture graph API: aggregation, scoping, evidence, limits."""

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


def test_directory_graph(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path, "07-circular")
    graph = client.get(f"/api/repositories/{repo_id}/architecture", params={"granularity": "directory"}).json()
    assert graph["meta"]["granularity"] == "directory"
    assert graph["nodes"]
    assert all(n["kind"] == "directory" for n in graph["nodes"])
    assert graph["meta"]["total_nodes"] >= 1
    assert graph["meta"]["truncated"] is False


def test_file_focus_scope(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path, "07-circular")
    graph = client.get(
        f"/api/repositories/{repo_id}/architecture",
        params={"granularity": "file", "focus": "a.py", "depth": 1, "direction": "both"},
    ).json()
    ids = {n["path"] for n in graph["nodes"]}
    assert "a.py" in ids
    assert "b.py" in ids
    edge_pairs = {(e["source"], e["target"]) for e in graph["edges"]}
    assert ("file:a.py", "file:b.py") in edge_pairs
    assert ("file:b.py", "file:a.py") in edge_pairs
    assert graph["edges"][0]["confidence"] == "confirmed"


def test_evidence_present(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path, "02-python-relative")
    graph = client.get(
        f"/api/repositories/{repo_id}/architecture",
        params={"granularity": "file", "focus": "main.py", "depth": 1},
    ).json()
    assert any(e["evidence_sample"] and e["evidence_line"] for e in graph["edges"])


def test_node_limit_and_external(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path, "03-javascript")
    graph = client.get(
        f"/api/repositories/{repo_id}/architecture",
        params={"granularity": "file", "limit": 2, "include_external": True},
    ).json()
    assert len(graph["nodes"]) <= 2
    assert graph["meta"]["truncated"] is True
    assert graph["meta"]["node_limit"] == 2


def test_unresolved_never_edge(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path, "08-unresolved")
    graph = client.get(
        f"/api/repositories/{repo_id}/architecture",
        params={"granularity": "file", "include_external": True},
    ).json()
    targets = {e["target"] for e in graph["edges"]}
    assert not any("missing" in t for t in targets)
