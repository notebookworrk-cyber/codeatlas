"""Global search and settings."""

from __future__ import annotations

import shutil
import time
from pathlib import Path


def _scan(client, tmp_path: Path) -> str:  # type: ignore[no-untyped-def]
    src = Path(__file__).resolve().parent.parent.parent / "fixtures" / "02-python-relative"
    dest = tmp_path / "02-python-relative"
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


def test_search_groups(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path)
    r = client.get(f"/api/repositories/{repo_id}/search", params={"q": "pkg"})
    assert r.status_code == 200
    body = r.json()
    kinds = {item["kind"] for item in body["results"]}
    assert "file" in kinds
    assert "symbol" in kinds or "import" in kinds

    r = client.get(f"/api/repositories/{repo_id}/search", params={"q": "run"})
    assert any(item["title"] == "run" for item in r.json()["results"])

    empty = client.get(f"/api/repositories/{repo_id}/search")
    assert empty.json()["results"] == []


def test_settings_update(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id = _scan(client, tmp_path)
    r = client.put(
        f"/api/repositories/{repo_id}/settings",
        json={"exclusions": ["*.log"], "use_gitignore": False, "max_file_size_bytes": 4096},
    )
    assert r.status_code == 200
    settings = r.json()["settings"]
    assert settings["exclusions"] == ["*.log"]
    assert settings["use_gitignore"] is False
    assert settings["max_file_size_bytes"] == 4096
