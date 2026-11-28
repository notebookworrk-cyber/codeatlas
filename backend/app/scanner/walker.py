"""Safe, cancellable directory traversal. Never follows symlinks outside root."""

from __future__ import annotations

import os
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.scanner.classifier import SUPPORTED_LANGUAGES, classify_extension, is_binary_path
from app.scanner.hashing import sha256_file
from app.scanner.ignore import IgnoreRules
from app.scanner.security import is_within

ProgressCallback = Callable[[dict[str, Any]], None]


@dataclass
class ScannedFile:
    relative_path: str
    filename: str
    extension: str | None
    language: str
    size: int
    content_hash: str | None
    is_binary: bool
    is_source: bool
    parse_status: str


@dataclass
class ScanError:
    path: str
    message: str


@dataclass
class ScanOutcome:
    files: list[ScannedFile] = field(default_factory=list)
    errors: list[ScanError] = field(default_factory=list)
    scanned_dirs: int = 0
    skipped_symlinks: int = 0
    skipped_excluded: int = 0
    skipped_size: int = 0
    skipped_binary: int = 0
    truncated: bool = False


def _to_posix(path: str) -> str:
    return path.replace(os.sep, "/").replace("\\", "/")


def scan_repository(
    root: Path,
    *,
    exclusions: list[str] | None = None,
    use_gitignore: bool = True,
    max_file_size: int = 2 * 1024 * 1024,
    max_files: int | None = None,
    cancel_event: threading.Event | None = None,
    progress_cb: ProgressCallback | None = None,
    dry_run: bool = False,
) -> ScanOutcome:
    """Walk `root` safely, returning scanned file metadata. Never modifies the repo."""
    root = root.resolve()
    rules = IgnoreRules(root, extra_exclusions=exclusions, use_gitignore=use_gitignore)
    outcome = ScanOutcome()

    def emit(phase: str, **extra: Any) -> None:
        if progress_cb:
            progress_cb(
                {
                    "phase": phase,
                    "scanned_files": len(outcome.files),
                    "scanned_dirs": outcome.scanned_dirs,
                    "errors": len(outcome.errors),
                    "skipped_symlinks": outcome.skipped_symlinks,
                    "skipped_excluded": outcome.skipped_excluded,
                    "skipped_size": outcome.skipped_size,
                    **extra,
                }
            )

    def cancelled() -> bool:
        return bool(cancel_event and cancel_event.is_set())

    # Iterative walk for cancellation responsiveness.
    dir_stack: list[Path] = [root]
    emit("discover", current=str(root))

    while dir_stack:
        if cancelled():
            emit("cancelled")
            return outcome

        dirpath = dir_stack.pop()

        # listdir to control permission errors
        try:
            entries = list(os.scandir(dirpath))
        except OSError as exc:
            outcome.errors.append(ScanError(path=_to_posix(str(dirpath)), message=str(exc)))
            continue

        outcome.scanned_dirs += 1

        # directories (push for traversal), files processed below
        for entry in entries:
            if cancelled():
                emit("cancelled")
                return outcome
            try:
                name = entry.name
                full = os.path.join(dirpath, name)
                rel = _to_posix(os.path.relpath(full, root))
            except OSError as exc:
                outcome.errors.append(ScanError(path=name, message=str(exc)))
                continue

            # Never follow symlinks; record them.
            try:
                if entry.is_symlink():
                    outcome.skipped_symlinks += 1
                    continue
            except OSError:
                outcome.skipped_symlinks += 1
                continue

            # Containment safety (belt + suspenders).
            if not is_within(root, Path(full)):
                outcome.skipped_symlinks += 1
                continue

            try:
                is_dir = entry.is_dir(follow_symlinks=False)
            except OSError as exc:
                outcome.errors.append(ScanError(path=rel, message=str(exc)))
                continue

            if is_dir:
                child_rel = rel
                if rules.is_excluded_dir(child_rel):
                    outcome.skipped_excluded += 1
                    continue
                dir_stack.append(Path(full))
                continue

            try:
                is_file = entry.is_file(follow_symlinks=False)
            except OSError as exc:
                outcome.errors.append(ScanError(path=rel, message=str(exc)))
                continue
            if not is_file:
                continue

            if rules.is_excluded_file(rel):
                outcome.skipped_excluded += 1
                continue

            try:
                stat = entry.stat(follow_symlinks=False)
                size = stat.st_size
            except OSError as exc:
                outcome.errors.append(ScanError(path=rel, message=str(exc)))
                continue

            if size > max_file_size:
                outcome.skipped_size += 1
                continue

            language, extension, is_source = classify_extension(name)

            try:
                binary = is_binary_path(full)
            except OSError:
                binary = True

            if binary:
                outcome.skipped_binary += 1

            content_hash: str | None = None
            if not dry_run and not binary:
                try:
                    content_hash = sha256_file(full)
                except OSError as exc:
                    outcome.errors.append(ScanError(path=rel, message=f"hash failed: {exc}"))
                    content_hash = None

            if binary:
                parse_status = "binary"
            elif not is_source:
                parse_status = "unsupported"
            elif language in SUPPORTED_LANGUAGES:
                parse_status = "pending"
            else:
                parse_status = "unsupported"

            outcome.files.append(
                ScannedFile(
                    relative_path=rel,
                    filename=name,
                    extension=extension,
                    language=language,
                    size=size,
                    content_hash=content_hash,
                    is_binary=binary,
                    is_source=is_source,
                    parse_status=parse_status,
                )
            )

            if max_files is not None and len(outcome.files) >= max_files:
                outcome.truncated = True
                emit("truncated", current=rel)
                return outcome

            if len(outcome.files) % 500 == 0:
                emit("discover", current=rel)

    emit("discover_done")
    return outcome
