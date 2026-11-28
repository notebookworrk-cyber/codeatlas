"""Repository onboarding + scanning API."""

from __future__ import annotations

import time
from pathlib import Path


def _wait_done(client, repo_id: str, timeout: float = 10.0) -> dict:  # type: ignore[no-untyped-def]
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        r = client.get(f"/api/repositories/{repo_id}/scan-status")
        assert r.status_code == 200
        last = r.json()
        if last["status"] in ("completed", "cancelled", "failed", "interrupted"):
            return last
        time.sleep(0.05)
    return last


def _make_repo(tmp_path: Path) -> Path:
    root = tmp_path / "sample"
    root.mkdir()
    (root / "main.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    (root / "lib").mkdir()
    (root / "lib" / "util.py").write_text("def helper():\n    return 2\n", encoding="utf-8")
    (root / "app.js").write_text("export const x = 1;\n", encoding="utf-8")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "junk.js").write_text("module.exports={}\n", encoding="utf-8")
    (root / "README.md").write_text("# sample\n", encoding="utf-8")
    return root


def test_inspect_endpoint(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    root = _make_repo(tmp_path)
    r = client.post("/api/repositories/inspect", json={"path": str(root)})
    assert r.status_code == 200
    body = r.json()
    assert body["can_read"] is True
    assert body["name"] == "sample"
    assert body["estimated_file_count"] >= 3
    assert body["default_exclusions"]
    langs = {item["language"] for item in body["detected_languages"]}
    assert "python" in langs
    assert "javascript" in langs
    # inspect does not persist
    assert client.get("/api/repositories").json()["total"] == 0


def test_inspect_rejects_missing(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    r = client.post("/api/repositories/inspect", json={"path": str(tmp_path / "nope")})
    assert r.status_code == 404


def test_open_scan_and_explore(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    root = _make_repo(tmp_path)
    r = client.post("/api/repositories", json={"path": str(root), "name": "Sample", "start_scan": False})
    assert r.status_code == 201
    repo = r.json()
    repo_id = repo["id"]
    assert repo["name"] == "Sample"
    assert repo["root_path"]
    assert repo["index_state"] == "none"

    # scan
    r = client.post(f"/api/repositories/{repo_id}/scan", json={"mode": "full"})
    assert r.status_code == 202
    status = _wait_done(client, repo_id)
    assert status["status"] == "completed", status
    assert status["stats"]["scanned_files"] >= 3

    # list repositories
    items = client.get("/api/repositories").json()["items"]
    assert any(i["id"] == repo_id for i in items)

    # get repository shows indexed
    got = client.get(f"/api/repositories/{repo_id}").json()
    assert got["index_state"] == "indexed"

    # files paginated + search
    page = client.get(f"/api/repositories/{repo_id}/files", params={"page_size": 100}).json()
    paths = {f["relative_path"] for f in page["items"]}
    assert "main.py" in paths
    assert "lib/util.py" in paths
    assert "app.js" in paths
    assert not any(p.startswith("node_modules/") for p in paths)
    assert page["total"] >= 3

    filtered = client.get(f"/api/repositories/{repo_id}/files", params={"language": "python"}).json()
    assert all(f["language"] == "python" for f in filtered["items"])

    # tree
    tree = client.get(f"/api/repositories/{repo_id}/tree").json()
    assert tree["nodes"][0]["kind"] == "directory"
    assert any(c["name"] == "main.py" for c in tree["nodes"][0]["children"])

    # source
    file_id = next(f["id"] for f in page["items"] if f["relative_path"] == "main.py")
    src = client.get(f"/api/repositories/{repo_id}/files/{file_id}/source").json()
    assert "def main" in src["content"]
    assert src["truncated"] is False
    assert src["encoding"] == "utf-8"

    # repository unchanged
    assert (root / "main.py").read_text(encoding="utf-8") == "def main():\n    return 1\n"

    # delete metadata only
    r = client.delete(f"/api/repositories/{repo_id}")
    assert r.status_code == 204
    assert root.exists() and (root / "main.py").exists()
    assert client.get(f"/api/repositories/{repo_id}").status_code == 404


def test_scan_status_no_run(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    root = _make_repo(tmp_path)
    repo = client.post("/api/repositories", json={"path": str(root), "start_scan": False}).json()
    status = client.get(f"/api/repositories/{repo['id']}/scan-status").json()
    assert status["status"] == "none"


def test_cancel_scan_endpoint(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    root = _make_repo(tmp_path)
    repo = client.post("/api/repositories", json={"path": str(root), "start_scan": False}).json()
    # No active scan -> cancelled False, but repo exists
    r = client.post(f"/api/repositories/{repo['id']}/cancel-scan")
    assert r.status_code == 202
    assert r.json()["cancelled"] is False
