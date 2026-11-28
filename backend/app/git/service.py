"""Read-only Git operations. No checkout, reset, commit, push or working-tree mutation."""

from __future__ import annotations

import re
from datetime import UTC
from pathlib import Path
from typing import Any

from app.core.errors import AppError
from app.schemas.git import (
    ChangedFile,
    CommitDetail,
    CommitOut,
    CommitPage,
    CompareResult,
    GitBranch,
    GitStatus,
)
from git import BadName, GitCommandError, GitError, Repo

MAX_PATCH_CHARS = 20_000
MAX_DIFF_FILES = 500

_DIFF_HEADER = re.compile(r"^a/(.*?) b/(.*)$")


def open_repo(root: str) -> Repo:
    try:
        return Repo(Path(root), search_parent_directories=False)
    except (GitError, OSError, ValueError) as exc:
        raise AppError("not_a_git_repository", f"Not a Git repository: {exc}", status_code=400) from exc


def _iso(dt: Any) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        return str(dt.replace(tzinfo=UTC).isoformat())
    return str(dt.isoformat())


def _commit_out(commit: Any) -> CommitOut:
    return CommitOut(
        sha=commit.hexsha,
        short=commit.hexsha[:12],
        author=commit.author.name,
        author_email=commit.author.email,
        date=_iso(commit.committed_datetime),
        message=commit.message.strip()[:2000],
        parents=[p.hexsha for p in commit.parents],
    )


def git_status(root: str) -> GitStatus:
    try:
        repo = open_repo(root)
        head = repo.head.commit
        branch = None if repo.head.is_detached else repo.active_branch.name
        branches = [
            GitBranch(name=h.name, is_current=(not repo.head.is_detached and h.name == branch), commit=h.commit.hexsha[:12])
            for h in repo.heads
        ]
        modified = sorted({d.b_path or d.a_path or "" for d in repo.index.diff(None) if (d.b_path or d.a_path)})
        staged = sorted({d.b_path or d.a_path or "" for d in repo.index.diff("HEAD") if (d.b_path or d.a_path)})
        untracked = sorted(repo.untracked_files)
        return GitStatus(
            is_repo=True,
            branch=branch,
            detached=bool(repo.head.is_detached),
            head_sha=head.hexsha,
            head_message=str(head.message).strip()[:500],
            head_author=head.author.name,
            head_date=_iso(head.committed_datetime),
            modified=modified,
            staged=staged,
            untracked=untracked,
            clean=not (modified or staged or untracked),
            branches=branches,
        )
    except AppError as exc:
        return GitStatus(is_repo=False, branch=None, detached=False, head_sha=None, head_message=None, head_author=None, head_date=None, clean=True, error=exc.message)
    except (GitCommandError, OSError, ValueError) as exc:
        return GitStatus(is_repo=False, branch=None, detached=False, head_sha=None, head_message=None, head_author=None, head_date=None, clean=True, error=str(exc))


def list_commits(root: str, *, page: int = 1, page_size: int = 30) -> CommitPage:
    repo = open_repo(root)
    page = max(1, page)
    page_size = max(1, min(page_size, 100))
    try:
        commits = list(repo.iter_commits(max_count=page * page_size + 1))
    except (GitCommandError, ValueError) as exc:
        raise AppError("git_error", str(exc), status_code=400) from exc
    start = (page - 1) * page_size
    selected = commits[start : start + page_size]
    return CommitPage(
        items=[_commit_out(c) for c in selected],
        page=page,
        page_size=page_size,
        has_more=len(commits) > start + page_size,
    )


def commit_detail(root: str, sha: str) -> CommitDetail:
    repo = open_repo(root)
    try:
        commit = repo.commit(sha)
        text = repo.git.show("--format=", "--no-color", "--no-ext-diff", "--find-renames", sha)
    except (BadName, GitCommandError, ValueError) as exc:
        raise AppError("commit_not_found", f"Commit not found: {sha}", status_code=404) from exc
    return CommitDetail(commit=_commit_out(commit), files=_parse_diff(text))


def compare_commits(root: str, base: str, head: str) -> CompareResult:
    repo = open_repo(root)
    try:
        b = repo.commit(base)
        h = repo.commit(head)
        text = repo.git.diff("--no-color", "--no-ext-diff", "--find-renames", b.hexsha, h.hexsha)
    except (BadName, GitCommandError, ValueError) as exc:
        raise AppError("git_compare_failed", f"Cannot compare commits: {exc}", status_code=400) from exc

    files = _parse_diff(text)
    return CompareResult(
        base=b.hexsha,
        head=h.hexsha,
        base_short=b.hexsha[:12],
        head_short=h.hexsha[:12],
        changes=files[:MAX_DIFF_FILES],
        added=sum(1 for f in files if f.status == "A"),
        modified=sum(1 for f in files if f.status == "M"),
        deleted=sum(1 for f in files if f.status == "D"),
        renamed=sum(1 for f in files if f.status == "R"),
        truncated=len(files) > MAX_DIFF_FILES,
    )


def _parse_diff(text: str) -> list[ChangedFile]:
    out: list[ChangedFile] = []
    for block in text.split("diff --git ")[1:]:
        lines = block.splitlines()
        header = lines[0] if lines else ""
        match = _DIFF_HEADER.match(header)
        if not match:
            continue
        old, new = match.group(1), match.group(2)
        status = "M"
        old_path: str | None = None
        body = "\n".join(lines[1:])
        if "new file mode" in body:
            status = "A"
        elif "deleted file mode" in body:
            status = "D"
        elif "rename from" in body:
            status = "R"
            rm = re.search(r"^rename from (.+)$", body, re.M)
            old_path = rm.group(1) if rm else old
        path = str(old_path if status == "D" else new or old)
        patch = body[:MAX_PATCH_CHARS] or None
        out.append(
            ChangedFile(
                path=path,
                old_path=old_path,
                status=status,
                patch=patch,
                patch_truncated=len(body) > MAX_PATCH_CHARS,
            )
        )
    return out
