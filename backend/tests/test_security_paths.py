"""Path traversal and symlink safety."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from app.core.errors import AppError
from app.scanner.security import canonical_repo_root, safe_resolve


def test_canonical_repo_root(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    assert canonical_repo_root(str(repo)) == repo.resolve()
    with pytest.raises(AppError):
        canonical_repo_root(str(tmp_path / "nope"))
    with pytest.raises(AppError):
        canonical_repo_root(str(repo / "file.txt"))  # not a directory


def test_safe_resolve_blocks_traversal(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    (root / "a").mkdir()
    (root / "a" / "b.py").write_text("x=1\n", encoding="utf-8")

    assert safe_resolve(root, "a/b.py").name == "b.py"
    assert safe_resolve(root, "a/./b.py").name == "b.py"

    with pytest.raises(AppError):
        safe_resolve(root, "../outside")
    with pytest.raises(AppError):
        safe_resolve(root, "a/../../etc")
    with pytest.raises(AppError):
        safe_resolve(root, "/etc/passwd")
    with pytest.raises(AppError):
        safe_resolve(root, "\\\\server\\share")
    with pytest.raises(AppError):
        safe_resolve(root, "C:\\Windows\\win.ini")
    with pytest.raises(AppError):
        safe_resolve(root, "~/secret")


def test_safe_resolve_blocks_symlink_escape(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret").write_text("x", encoding="utf-8")
    try:
        os.symlink(outside / "secret", root / "link", target_is_directory=False)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation not permitted")
    with pytest.raises(AppError):
        safe_resolve(root, "link")
