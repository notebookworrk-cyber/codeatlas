"""Read-only Git intelligence tests."""

from __future__ import annotations

import subprocess
from pathlib import Path


def _run(root: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True)
    return proc.stdout.strip()


def _git_repo(tmp_path: Path) -> tuple[Path, str, str]:
    root = tmp_path / "gitrepo"
    root.mkdir()
    _run(root, "init", "-b", "main")
    _run(root, "config", "user.email", "test@example.com")
    _run(root, "config", "user.name", "Test User")

    (root / "core.py").write_text("X = 1\n", encoding="utf-8")
    (root / "a.py").write_text("from core import X\n\nY = X + 1\n", encoding="utf-8")
    _run(root, "add", ".")
    _run(root, "commit", "-m", "initial")
    first = _run(root, "rev-parse", "HEAD")

    (root / "a.py").write_text("from core import X\n\nY = X + 2\n", encoding="utf-8")
    (root / "b.py").write_text("from a import Y\n", encoding="utf-8")
    _run(root, "add", ".")
    _run(root, "commit", "-m", "add b")
    second = _run(root, "rev-parse", "HEAD")

    (root / "untracked.txt").write_text("not committed\n", encoding="utf-8")
    return root, first, second


def _open(client, tmp_path: Path) -> tuple[str, Path, str, str]:  # type: ignore[no-untyped-def]
    root, first, second = _git_repo(tmp_path)
    repo = client.post("/api/repositories", json={"path": str(root), "start_scan": False}).json()
    return repo["id"], root, first, second


def test_git_status(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id, root, first, second = _open(client, tmp_path)
    status = client.get(f"/api/repositories/{repo_id}/git/status").json()
    assert status["is_repo"] is True
    assert status["branch"] == "main"
    assert status["detached"] is False
    assert status["head_sha"] == second
    assert status["head_message"] == "add b"
    assert status["untracked"] == ["untracked.txt"]
    assert status["clean"] is False
    assert any(b["name"] == "main" and b["is_current"] for b in status["branches"])


def test_commits_and_detail(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id, root, first, second = _open(client, tmp_path)
    page = client.get(f"/api/repositories/{repo_id}/git/commits", params={"page_size": 10}).json()
    assert page["page"] == 1
    assert page["has_more"] is False
    assert [c["sha"] for c in page["items"]] == [second, first]

    detail = client.get(f"/api/repositories/{repo_id}/git/commits/{second}").json()
    assert detail["commit"]["sha"] == second
    statuses = {f["status"]: f["path"] for f in detail["files"]}
    assert statuses.get("A") == "b.py"
    assert "a.py" in statuses.values()


def test_compare_commits(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id, root, first, second = _open(client, tmp_path)
    result = client.post(
        f"/api/repositories/{repo_id}/git/compare",
        json={"base": first, "head": second},
    ).json()
    assert result["base"] == first
    assert result["head"] == second
    assert result["added"] >= 1
    assert any(c["path"] == "b.py" and c["status"] == "A" for c in result["changes"])


def test_architecture_evolution(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id, root, first, second = _open(client, tmp_path)
    before = _run(root, "status", "--porcelain")
    delta = client.post(
        f"/api/repositories/{repo_id}/git/compare-architecture",
        json={"base": first, "head": second, "include_architecture": True},
    ).json()
    assert delta["base"] == first
    assert delta["head"] == second
    assert "b.py" in delta["added_nodes"]
    assert ["b.py", "a.py"] in delta["added_edges"]
    assert delta["analyzed_base_files"] >= 2
    assert delta["analyzed_head_files"] >= delta["analyzed_base_files"]
    assert any("no checkout" in text for text in delta["limitations"])

    # read-only: working tree unchanged
    assert _run(root, "status", "--porcelain") == before


def test_non_git_repository(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "a.txt").write_text("x", encoding="utf-8")
    repo = client.post("/api/repositories", json={"path": str(plain), "start_scan": False}).json()
    status = client.get(f"/api/repositories/{repo['id']}/git/status").json()
    assert status["is_repo"] is False
    assert status["error"]
