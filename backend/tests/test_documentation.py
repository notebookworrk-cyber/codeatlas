"""Documentation generation and export from real analysis."""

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


def test_generate_documentation(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path, "02-python-relative")
    r = client.post(f"/api/repositories/{repo_id}/documentation/generate")
    assert r.status_code == 200
    doc = r.json()
    assert doc["project"]["name"] == "02-python-relative"
    assert doc["project"]["file_count"] >= 5
    assert any(m["path"] == "pkg/a.py" and m["symbols"] for m in doc["modules"])
    assert any(d["source"] == "pkg/a.py" and d["target"] == "pkg/b.py" for d in doc["dependencies"])
    assert doc["health"] and doc["health"]["total_loc"] > 0
    assert doc["parsed_facts_note"]
    assert any("Static analysis only" in x for x in doc["limitations"])


def test_export_formats(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path, "02-python-relative")
    md = client.get(f"/api/repositories/{repo_id}/documentation/export", params={"format": "md"})
    assert md.status_code == 200
    assert "## Module documentation" in md.text
    assert "`pkg/a.py`" in md.text

    html = client.get(f"/api/repositories/{repo_id}/documentation/export", params={"format": "html"})
    assert html.status_code == 200
    assert "<html" in html.text and "<h2>" in html.text
    assert "#101116" in html.text  # self-contained dark theme

    js = client.get(f"/api/repositories/{repo_id}/documentation/export", params={"format": "json"})
    assert js.status_code == 200
    body = js.json()
    assert body["repository_id"] == repo_id


def test_graph_svg_export(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path, "07-circular")
    r = client.get(f"/api/repositories/{repo_id}/documentation/graph.svg", params={"granularity": "file"})
    assert r.status_code == 200
    assert r.text.startswith("<svg")
    assert "a.py" in r.text and "b.py" in r.text
    assert "marker-end" in r.text
