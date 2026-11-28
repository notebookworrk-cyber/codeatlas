"""Repository service."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select

from app.config import DEFAULT_EXCLUDED_DIRS, get_settings
from app.core.errors import AppError
from app.database.engine import session_scope
from app.models.repository import Repository
from app.scanner.classifier import SUPPORTED_LANGUAGES
from app.scanner.hashing import fingerprint_repository
from app.scanner.security import canonical_repo_root
from app.scanner.walker import scan_repository
from app.schemas.repository import (
    LanguageCount,
    RepositoryInspection,
    RepositorySettings,
    RepositorySummary,
)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _read_git_branch(root: Path) -> str | None:
    head = root / ".git" / "HEAD"
    try:
        text = head.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None
    if text.startswith("ref:"):
        ref = text[4:].strip()
        return ref.removeprefix("refs/heads/") or None
    return text[:12] or None  # detached HEAD short sha


def inspect_repository(
    path: str,
    *,
    exclusions: list[str] | None = None,
    use_gitignore: bool = True,
    max_sample_files: int = 50_000,
) -> RepositoryInspection:
    root = canonical_repo_root(path)
    warnings: list[str] = []

    try:
        outcome = scan_repository(
            root,
            exclusions=exclusions or [],
            use_gitignore=use_gitignore,
            max_files=max_sample_files,
            dry_run=True,
        )
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"Scan preview partially failed: {exc}")
        outcome = scan_repository(root, exclusions=exclusions or [], use_gitignore=use_gitignore, dry_run=True, max_files=1000)

    lang_counts: dict[str, int] = {}
    size_bytes = 0
    for f in outcome.files:
        size_bytes += f.size
        lang_counts[f.language] = lang_counts.get(f.language, 0) + 1

    detected = [
        LanguageCount(language=lang, count=count)
        for lang, count in sorted(lang_counts.items(), key=lambda kv: kv[1], reverse=True)
    ]

    is_git = (root / ".git").exists()
    can_read = root.exists() and root.is_dir()

    return RepositoryInspection(
        path=str(root),
        name=root.name or str(root),
        is_git_repo=is_git,
        git_branch=_read_git_branch(root) if is_git else None,
        can_read=can_read,
        estimated_file_count=len(outcome.files),
        size_bytes=size_bytes,
        detected_languages=detected,
        default_exclusions=list(DEFAULT_EXCLUDED_DIRS),
        user_exclusions=list(exclusions or []),
        use_gitignore=use_gitignore,
        scan_limit_reached=outcome.truncated,
        warnings=warnings + [f"{len(outcome.errors)} unreadable paths"] if outcome.errors else warnings,
    )


def _to_settings(repo: Repository) -> RepositorySettings:
    try:
        data = json.loads(repo.settings_json or "{}")
    except json.JSONDecodeError:
        data = {}
    return RepositorySettings(
        exclusions=list(data.get("exclusions", [])),
        use_gitignore=bool(data.get("use_gitignore", True)),
        max_file_size_bytes=int(data.get("max_file_size_bytes", get_settings().max_file_size_bytes)),
    )


def create_repository(
    *,
    path: str,
    name: str | None = None,
    exclusions: list[str] | None = None,
    use_gitignore: bool = True,
) -> Repository:
    root = canonical_repo_root(path)
    root_str = str(root)

    settings = RepositorySettings(
        exclusions=list(exclusions or []),
        use_gitignore=use_gitignore,
        max_file_size_bytes=get_settings().max_file_size_bytes,
    )

    with session_scope() as session:
        existing = session.scalar(select(Repository).where(Repository.root_path == root_str))
        if existing is not None:
            return existing

        repo = Repository(
            id=str(uuid.uuid4()),
            name=(name or root.name or root_str).strip() or root_str,
            root_path=root_str,
            created_at=_now(),
            last_indexed_at=None,
            fingerprint=fingerprint_repository(root_str),
            index_state="none",
            settings_json=json.dumps(settings.model_dump()),
        )
        session.add(repo)
        session.commit()
        session.refresh(repo)
        return repo


def list_repositories() -> list[RepositorySummary]:
    with session_scope() as session:
        repos = session.scalars(select(Repository).order_by(Repository.created_at.desc())).all()
        return [
            RepositorySummary(
                id=r.id,
                name=r.name,
                root_path=r.root_path,
                created_at=r.created_at,
                last_indexed_at=r.last_indexed_at,
                index_state=r.index_state,
            )
            for r in repos
        ]


def get_repository(repository_id: str) -> Repository:
    with session_scope() as session:
        repo = session.get(Repository, repository_id)
        if repo is None:
            raise AppError("repository_not_found", "Repository not found.", status_code=404)
        return repo


def delete_repository(repository_id: str) -> None:
    with session_scope() as session:
        repo = session.get(Repository, repository_id)
        if repo is None:
            raise AppError("repository_not_found", "Repository not found.", status_code=404)
        session.delete(repo)
        session.commit()


def repository_settings(repo: Repository) -> RepositorySettings:
    return _to_settings(repo)


def update_repository_settings(
    repository_id: str,
    *,
    exclusions: list[str] | None = None,
    use_gitignore: bool | None = None,
    max_file_size_bytes: int | None = None,
) -> Repository:
    with session_scope() as session:
        repo = session.get(Repository, repository_id)
        if repo is None:
            raise AppError("repository_not_found", "Repository not found.", status_code=404)
        current = _to_settings(repo)
        if exclusions is not None:
            current.exclusions = list(exclusions)
        if use_gitignore is not None:
            current.use_gitignore = use_gitignore
        if max_file_size_bytes is not None:
            current.max_file_size_bytes = max_file_size_bytes
        repo.settings_json = json.dumps(current.model_dump())
        session.commit()
        session.refresh(repo)
        return repo


def supported_languages() -> list[str]:
    return sorted(SUPPORTED_LANGUAGES)
