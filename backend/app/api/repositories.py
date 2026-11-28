"""Repository onboarding, scanning, file explorer API."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Query, Response
from fastapi.responses import StreamingResponse

from app.analysis.job_manager import JOB_MANAGER
from app.analysis.scan_service import cancel_scan, scan_status, start_scan
from app.core.errors import AppError
from app.core.folder_picker import pick_directory
from app.models.repository import Repository as RepositoryModel
from app.schemas.file import FileOut, FilePage, FileTree, SourceContent, TreeNode
from app.schemas.repository import (
    PickDirectoryRequest,
    PickDirectoryResponse,
    Repository,
    RepositoryCreate,
    RepositoryInspection,
    RepositoryInspectRequest,
    RepositoryList,
    RepositorySettings,
    RepositorySummary,
)
from app.schemas.scan import ScanRunAccepted, ScanStartRequest, ScanStatus
from app.schemas.search import UpdateSettingsRequest
from app.services.file_service import build_tree, get_file, list_files, read_source
from app.services.repository_service import (
    create_repository,
    delete_repository,
    get_repository,
    inspect_repository,
    list_repositories,
    repository_settings,
    supported_languages,
    update_repository_settings,
)

router = APIRouter(prefix="/api/repositories", tags=["repositories"])

_SSE_TERMINAL = {"done", "cancelled", "error"}


def _repository_summary(repo: RepositoryModel) -> RepositorySummary:
    return RepositorySummary(
        id=repo.id,
        name=repo.name,
        root_path=repo.root_path,
        created_at=repo.created_at,
        last_indexed_at=repo.last_indexed_at,
        index_state=repo.index_state,
    )


def _repository(repo: RepositoryModel) -> Repository:
    s = repository_settings(repo)
    return Repository(
        id=repo.id,
        name=repo.name,
        root_path=repo.root_path,
        created_at=repo.created_at,
        last_indexed_at=repo.last_indexed_at,
        fingerprint=repo.fingerprint,
        index_state=repo.index_state,
        settings=RepositorySettings(
            exclusions=s.exclusions,
            use_gitignore=s.use_gitignore,
            max_file_size_bytes=s.max_file_size_bytes,
        ),
    )


@router.post("/pick-directory", response_model=PickDirectoryResponse)
def pick_directory_endpoint(payload: PickDirectoryRequest) -> PickDirectoryResponse:
    path = pick_directory(payload.initial_dir)
    return PickDirectoryResponse(path=path)


@router.post("/inspect", response_model=RepositoryInspection)
def inspect_endpoint(payload: RepositoryInspectRequest) -> RepositoryInspection:
    return inspect_repository(
        payload.path,
        exclusions=payload.exclusions,
        use_gitignore=payload.use_gitignore,
    )


@router.post("", response_model=Repository, status_code=201)
def create_endpoint(payload: RepositoryCreate) -> Repository:
    repo = create_repository(
        path=payload.path,
        name=payload.name,
        exclusions=payload.exclusions,
        use_gitignore=payload.use_gitignore,
    )
    return _repository(repo)


@router.get("", response_model=RepositoryList)
def list_endpoint() -> RepositoryList:
    items = list_repositories()
    return RepositoryList(items=items, total=len(items))


@router.get("/supported-languages", response_model=list[str])
def supported_languages_endpoint() -> list[str]:
    return supported_languages()


@router.get("/{repository_id}", response_model=Repository)
def get_endpoint(repository_id: str) -> Repository:
    return _repository(get_repository(repository_id))


@router.put("/{repository_id}/settings", response_model=Repository)
def update_settings_endpoint(repository_id: str, payload: UpdateSettingsRequest) -> Repository:
    return _repository(
        update_repository_settings(
            repository_id,
            exclusions=payload.exclusions,
            use_gitignore=payload.use_gitignore,
            max_file_size_bytes=payload.max_file_size_bytes,
        )
    )


@router.delete("/{repository_id}", status_code=204, response_class=Response)
def delete_endpoint(repository_id: str) -> Response:
    # Removes CODEATLAS metadata only; never touches repository files.
    delete_repository(repository_id)
    return Response(status_code=204)


# ---- scanning ----

@router.post("/{repository_id}/scan", response_model=ScanRunAccepted, status_code=202)
def scan_endpoint(repository_id: str, payload: ScanStartRequest) -> ScanRunAccepted:
    run_id = start_scan(
        repository_id,
        mode=payload.mode,
        exclusions_override=payload.exclusions,
    )
    return ScanRunAccepted(run_id=run_id, repository_id=repository_id, status="queued")


@router.get("/{repository_id}/scan-status", response_model=ScanStatus)
def scan_status_endpoint(repository_id: str) -> ScanStatus:
    return scan_status(repository_id)


@router.post("/{repository_id}/cancel-scan", status_code=202)
def cancel_scan_endpoint(repository_id: str) -> dict[str, bool]:
    # Ensure repository exists
    get_repository(repository_id)
    cancelled = cancel_scan(repository_id)
    return {"cancelled": cancelled}


@router.get("/{repository_id}/scan-events")
def scan_events_endpoint(repository_id: str) -> StreamingResponse:
    get_repository(repository_id)
    job = JOB_MANAGER.active_job(repository_id)
    if job is None:
        raise AppError("no_active_scan", "No active scan to stream.", status_code=404)

    async def event_gen() -> AsyncIterator[str]:
        while True:
            event = await asyncio.to_thread(job.queue.get)
            data = json.dumps(event["data"], separators=(",", ":"), ensure_ascii=False, default=str)
            yield f"event: {event['event']}\ndata: {data}\n\n"
            if event["event"] in _SSE_TERMINAL:
                break

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---- files ----

@router.get("/{repository_id}/tree", response_model=FileTree)
def tree_endpoint(repository_id: str) -> FileTree:
    repo = get_repository(repository_id)
    root_name = repo.root_path.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1] or repo.name
    node: TreeNode = build_tree(repository_id)
    return FileTree(root_name=root_name, repository_id=repository_id, nodes=[node])


@router.get("/{repository_id}/files", response_model=FilePage)
def files_endpoint(
    repository_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
    search: str | None = None,
    language: str | None = None,
    source_only: bool = False,
) -> FilePage:
    get_repository(repository_id)
    return list_files(
        repository_id,
        page=page,
        page_size=page_size,
        search=search,
        language=language,
        source_only=source_only,
    )


@router.get("/{repository_id}/files/{file_id}", response_model=FileOut)
def file_endpoint(repository_id: str, file_id: str) -> FileOut:
    return get_file(repository_id, file_id)


@router.get("/{repository_id}/files/{file_id}/source", response_model=SourceContent)
def source_endpoint(repository_id: str, file_id: str) -> SourceContent:
    return read_source(repository_id, file_id)
