"""Git intelligence API (read-only)."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.git.evolution import compare_architecture
from app.git.service import (
    commit_detail,
    compare_commits,
    git_status,
    list_commits,
    open_repo,
)
from app.schemas.git import (
    ArchitectureDelta,
    CommitDetail,
    CommitPage,
    CompareRequest,
    CompareResult,
    GitStatus,
)
from app.services.repository_service import get_repository

router = APIRouter(prefix="/api/repositories", tags=["git"])


@router.get("/{repository_id}/git/status", response_model=GitStatus)
def status_endpoint(repository_id: str) -> GitStatus:
    repo = get_repository(repository_id)
    return git_status(repo.root_path)


@router.get("/{repository_id}/git/commits", response_model=CommitPage)
def commits_endpoint(
    repository_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
) -> CommitPage:
    repo = get_repository(repository_id)
    return list_commits(repo.root_path, page=page, page_size=page_size)


@router.get("/{repository_id}/git/commits/{sha}", response_model=CommitDetail)
def commit_endpoint(repository_id: str, sha: str) -> CommitDetail:
    repo = get_repository(repository_id)
    return commit_detail(repo.root_path, sha)


@router.post("/{repository_id}/git/compare", response_model=CompareResult)
def compare_endpoint(repository_id: str, payload: CompareRequest) -> CompareResult:
    repo = get_repository(repository_id)
    return compare_commits(repo.root_path, payload.base, payload.head)


@router.post("/{repository_id}/git/compare-architecture", response_model=ArchitectureDelta)
def compare_architecture_endpoint(repository_id: str, payload: CompareRequest) -> ArchitectureDelta:
    repo = get_repository(repository_id)
    git_repo = open_repo(repo.root_path)
    base = git_repo.commit(payload.base).hexsha
    head = git_repo.commit(payload.head).hexsha
    return compare_architecture(git_repo, base, head)
