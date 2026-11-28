"""Scanner safety and correctness."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from app.scanner.walker import scan_repository


def _make_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    (root / "main.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    (root / "app.js").write_text("export const x = 1;\n", encoding="utf-8")
    (root / "README.md").write_text("# hi\n", encoding="utf-8")
    (root / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00binary")
    # excluded dirs
    for d in ("node_modules", ".git", "__pycache__", "dist", ".venv", "build", "target"):
        (root / d).mkdir()
        (root / d / "junk.py").write_text("import os\n", encoding="utf-8")
    # gitignore
    (root / ".gitignore").write_text("ignored.py\nsecrets/\n", encoding="utf-8")
    (root / "ignored.py").write_text("import os\n", encoding="utf-8")
    (root / "secrets").mkdir()
    (root / "secrets" / "key.txt").write_text("x", encoding="utf-8")
    # unusual names
    (root / "with space.py").write_text("import os\n", encoding="utf-8")
    (root / "name.with.dots.py").write_text("import os\n", encoding="utf-8")
    (root / "ünïcödé.py").write_text("import os\n", encoding="utf-8")
    return root


def test_exclusions_and_classification(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    out = scan_repository(root)
    paths = {f.relative_path for f in out.files}

    assert "main.py" in paths
    assert "app.js" in paths
    assert "README.md" in paths
    assert "logo.png" in paths  # indexed but marked binary, not parsed
    binary = next(f for f in out.files if f.filename == "logo.png")
    assert binary.is_binary is True
    assert binary.parse_status == "binary"

    # excluded directories
    assert not any(p.startswith("node_modules/") for p in paths)
    assert not any(p.startswith(".git/") for p in paths)
    assert not any(p.startswith("__pycache__/") for p in paths)
    assert not any(p.startswith("dist/") for p in paths)

    # gitignore
    assert "ignored.py" not in paths
    assert not any(p.startswith("secrets/") for p in paths)

    # unusual names preserved
    assert "with space.py" in paths
    assert "name.with.dots.py" in paths
    assert "ünïcödé.py" in paths

    # source vs non-source
    assert next(f for f in out.files if f.filename == "main.py").is_source is True
    assert next(f for f in out.files if f.filename == "README.md").is_source is False
    assert next(f for f in out.files if f.filename == "main.py").language == "python"


def test_gitignore_disabled(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    out = scan_repository(root, use_gitignore=False)
    paths = {f.relative_path for f in out.files}
    assert "ignored.py" in paths  # user-level .gitignore not applied
    assert not any(p.startswith("node_modules/") for p in paths)  # built-ins still apply


def test_user_exclusions(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    out = scan_repository(root, exclusions=["*.md", "app.js"])
    paths = {f.relative_path for f in out.files}
    assert "README.md" not in paths
    assert "app.js" not in paths
    assert "main.py" in paths


def test_file_size_cap(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    (root / "big.py").write_bytes(b"x" * 5000)
    (root / "small.py").write_bytes(b"x = 1\n")
    out = scan_repository(root, max_file_size=1000)
    paths = {f.relative_path for f in out.files}
    assert "small.py" in paths
    assert "big.py" not in paths
    assert out.skipped_size == 1


def test_cancellation(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    for i in range(200):
        (root / f"f{i}.py").write_text("x=1\n", encoding="utf-8")
    import threading

    event = threading.Event()
    event.set()
    out = scan_repository(root, cancel_event=event)
    assert out.files == []


def test_symlink_escape_not_followed(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    (root / "real.py").write_text("x=1\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("SECRET=1\n", encoding="utf-8")

    try:
        os.symlink(outside, root / "link_out", target_is_directory=True)
        os.symlink(outside / "secret.py", root / "secret_link.py")
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation not permitted on this system")

    out = scan_repository(root)
    paths = {f.relative_path for f in out.files}
    assert "real.py" in paths
    assert not any("secret" in p for p in paths)
    assert not any(p.startswith("link_out/") for p in paths)
    assert out.skipped_symlinks >= 1


def test_does_not_modify_repo(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    before = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    scan_repository(root)
    after = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    assert before == after
