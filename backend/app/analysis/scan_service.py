"""Scan orchestration: background thread, transactions, progress, cancellation."""

from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis.analysis_service import AnalysisCancelled, analyze_repository
from app.analysis.job_manager import JOB_MANAGER, ScanJob
from app.core.errors import AppError
from app.database.engine import session_scope
from app.models.analysis_run import AnalysisRun
from app.models.file import FileModel
from app.models.repository import Repository
from app.scanner.walker import ScannedFile, ScanOutcome, scan_repository
from app.schemas.scan import ScanStatus
from app.services.repository_service import repository_settings


def _now() -> str:
    return datetime.now(UTC).isoformat()


def start_scan(
    repository_id: str,
    *,
    mode: str = "full",
    exclusions_override: list[str] | None = None,
) -> str:
    # Validate repository + read settings outside the worker.
    with session_scope() as session:
        repo = session.get(Repository, repository_id)
        if repo is None:
            raise AppError("repository_not_found", "Repository not found.", status_code=404)
        root = repo.root_path
        name_settings = repository_settings(repo)
        repo_exclusions = name_settings.exclusions
        use_gitignore = name_settings.use_gitignore
        max_file_size = name_settings.max_file_size_bytes

    existing = JOB_MANAGER.active_job(repository_id)
    if existing is not None and not existing.finished:
        raise AppError("scan_in_progress", "A scan is already in progress for this repository.", status_code=409)

    exclusions = list(repo_exclusions if exclusions_override is None else exclusions_override)

    run_id = str(uuid.uuid4())
    job = ScanJob(id=run_id, repository_id=repository_id, status="queued")

    with session_scope() as session:
        session.add(
            AnalysisRun(
                id=run_id,
                repository_id=repository_id,
                kind="scan",
                mode=mode,
                status="queued",
                started_at=_now(),
                completed_at=None,
                progress_json="{}",
                stats_json="{}",
                error=None,
            )
        )
        session.commit()

    JOB_MANAGER.start(job)

    thread = threading.Thread(
        target=_run_scan,
        args=(job, root, exclusions, use_gitignore, max_file_size, mode),
        name=f"scan-{repository_id}",
        daemon=True,
    )
    thread.start()
    return run_id


def _run_scan(
    job: ScanJob,
    root: str,
    exclusions: list[str],
    use_gitignore: bool,
    max_file_size: int,
    mode: str,
) -> None:
    started = time.monotonic()
    repo_id = job.repository_id
    run_id = job.id

    def progress(update: dict[str, Any]) -> None:
        snapshot = {**update, "run_id": run_id, "repository_id": repo_id}
        job.emit("progress", snapshot)
        _update_run_progress(run_id, snapshot)

    try:
        job.status = "running"
        _update_run(run_id, status="running")
        _set_index_state(repo_id, "scanning")
        job.emit("started", {"run_id": run_id, "mode": mode})

        outcome = scan_repository(
            Path(root),
            exclusions=exclusions,
            use_gitignore=use_gitignore,
            max_file_size=max_file_size,
            cancel_event=job.cancel_event,
            progress_cb=progress,
        )

        if job.cancel_event.is_set():
            _finish_cancelled(job, started, outcome)
            return

        stats = _persist_scan(repo_id, run_id, outcome)
        # Analysis owns a write transaction; emitting events must not open a
        # second writer on the same SQLite database.
        def analysis_progress(update: dict[str, Any]) -> None:
            job.emit("progress", {**update, "run_id": run_id, "repository_id": repo_id})

        analysis_stats = analyze_repository(
            repo_id,
            run_id=run_id,
            mode=mode,
            cancel_event=job.cancel_event,
            progress_cb=analysis_progress,
        )
        stats.update(analysis_stats)
        stats["parsed"] = analysis_stats.get("parsed", 0)
        stats["failed"] = analysis_stats.get("failed", 0)
        stats["unresolved"] = analysis_stats.get("unresolved", 0)
        stats["duration_ms"] = int((time.monotonic() - started) * 1000)
        stats["mode"] = mode

        _update_run(run_id, status="completed", stats=stats, completed=True)
        _set_index_state(repo_id, "indexed", last_indexed_at=_now())
        job.status = "completed"
        job.emit("done", {"status": "completed", "stats": stats})
    except AnalysisCancelled:
        _update_run(run_id, status="cancelled", completed=True)
        _set_index_state(repo_id, "partial")
        job.status = "cancelled"
        job.emit("cancelled", {"status": "cancelled"})
    except Exception as exc:  # noqa: BLE001
        message = f"{type(exc).__name__}: {exc}"
        _update_run(run_id, status="failed", error=message, completed=True)
        _set_index_state(repo_id, "error")
        job.status = "failed"
        job.emit("error", {"message": message})
    finally:
        job.finished = True
        JOB_MANAGER.finish(repo_id)


def _finish_cancelled(job: ScanJob, started: float, outcome: ScanOutcome) -> None:
    stats = {
        "scanned_files": len(outcome.files),
        "scanned_dirs": outcome.scanned_dirs,
        "skipped_symlinks": outcome.skipped_symlinks,
        "skipped_excluded": outcome.skipped_excluded,
        "skipped_size": outcome.skipped_size,
        "skipped_binary": outcome.skipped_binary,
        "errors": len(outcome.errors),
        "duration_ms": int((time.monotonic() - started) * 1000),
        "cancelled": True,
    }
    _update_run(job.id, status="cancelled", stats=stats, completed=True)
    _set_index_state(job.repository_id, "partial")
    job.status = "cancelled"
    job.emit("cancelled", {"status": "cancelled", "stats": stats})


def _persist_scan(repository_id: str, run_id: str, outcome: ScanOutcome) -> dict[str, Any]:
    now = _now()
    scanned_paths = {f.relative_path for f in outcome.files}

    with session_scope() as session:
        existing = {
            f.relative_path: f
            for f in session.scalars(select(FileModel).where(FileModel.repository_id == repository_id)).all()
        }

        for sf in outcome.files:
            _upsert_file(session, repository_id, run_id, sf, now, existing.get(sf.relative_path))

        # remove files no longer present
        for path, f in existing.items():
            if path not in scanned_paths:
                session.delete(f)

        repo = session.get(Repository, repository_id)
        if repo is not None:
            repo.index_state = "indexed"

        session.commit()

    return {
        "scanned_files": len(outcome.files),
        "scanned_dirs": outcome.scanned_dirs,
        "source_files": sum(1 for f in outcome.files if f.is_source),
        "parsed": 0,
        "failed": 0,
        "skipped": outcome.skipped_excluded + outcome.skipped_size + outcome.skipped_binary + outcome.skipped_symlinks,
        "unresolved": 0,
        "skipped_symlinks": outcome.skipped_symlinks,
        "skipped_excluded": outcome.skipped_excluded,
        "skipped_size": outcome.skipped_size,
        "skipped_binary": outcome.skipped_binary,
        "errors": len(outcome.errors),
        "error_paths": [e.path for e in outcome.errors[:50]],
        "truncated": outcome.truncated,
    }


def _upsert_file(
    session: Session,
    repository_id: str,
    run_id: str,
    sf: ScannedFile,
    now: str,
    current: FileModel | None,
) -> None:
    if current is None:
        session.add(
            FileModel(
                id=str(uuid.uuid4()),
                repository_id=repository_id,
                relative_path=sf.relative_path,
                filename=sf.filename,
                extension=sf.extension,
                language=sf.language,
                size=sf.size,
                content_hash=sf.content_hash,
                parse_status=_canonical_parse_status(sf.parse_status),
                analysis_state=_initial_analysis_state(sf.parse_status),
                is_binary=sf.is_binary,
                is_source=sf.is_source,
                last_seen_run_id=run_id,
                created_at=now,
                updated_at=now,
            )
        )
        return

    changed = (
        current.content_hash != sf.content_hash
        or current.language != sf.language
        or current.size != sf.size
        or current.is_binary != sf.is_binary
        or current.is_source != sf.is_source
    )
    current.filename = sf.filename
    current.extension = sf.extension
    current.language = sf.language
    current.size = sf.size
    current.content_hash = sf.content_hash
    current.is_binary = sf.is_binary
    current.is_source = sf.is_source
    current.last_seen_run_id = run_id
    current.updated_at = now
    if changed:
        # The last successful parse outcome remains visible until analysis
        # replaces it; the analysis state is what marks the data as stale.
        current.analysis_state = _initial_analysis_state(sf.parse_status)
        if sf.parse_status in {"binary", "unsupported"}:
            current.parse_status = _canonical_parse_status(sf.parse_status)


def _canonical_parse_status(status: str) -> str:
    return {"ok": "success", "error": "failed", "binary": "skipped"}.get(status, status)


def _initial_analysis_state(status: str) -> str:
    if status == "binary":
        return "skipped"
    if status == "unsupported":
        return "unsupported"
    return "stale"


def _update_run(
    run_id: str,
    *,
    status: str,
    stats: dict[str, Any] | None = None,
    error: str | None = None,
    completed: bool = False,
) -> None:
    with session_scope() as session:
        run = session.get(AnalysisRun, run_id)
        if run is None:
            return
        run.status = status
        if stats is not None:
            run.stats_json = json.dumps(stats, separators=(",", ":"), ensure_ascii=False)
        if error is not None:
            run.error = error
        if completed:
            run.completed_at = _now()
        session.commit()


def _update_run_progress(run_id: str, progress: dict[str, Any]) -> None:
    with session_scope() as session:
        run = session.get(AnalysisRun, run_id)
        if run is None:
            return
        run.progress_json = json.dumps(progress, separators=(",", ":"), ensure_ascii=False, default=str)
        session.commit()


def _set_index_state(repository_id: str, state: str, *, last_indexed_at: str | None = None) -> None:
    with session_scope() as session:
        repo = session.get(Repository, repository_id)
        if repo is None:
            return
        repo.index_state = state
        if last_indexed_at is not None:
            repo.last_indexed_at = last_indexed_at
        session.commit()


def scan_status(repository_id: str) -> ScanStatus:
    job = JOB_MANAGER.active_job(repository_id)
    with session_scope() as session:
        repo = session.get(Repository, repository_id)
        if repo is None:
            raise AppError("repository_not_found", "Repository not found.", status_code=404)
        run = session.scalars(
            select(AnalysisRun)
            .where(AnalysisRun.repository_id == repository_id)
            .order_by(AnalysisRun.started_at.desc())
        ).first()

        active_status = job.status if (job and not job.finished) else None
        if active_status:
            status = active_status
        elif run is not None:
            status = run.status
        else:
            status = "none"

        progress = json.loads(run.progress_json) if run and run.progress_json else {}
        stats = json.loads(run.stats_json) if run and run.stats_json else {}
        return ScanStatus(
            run_id=run.id if run else None,
            repository_id=repository_id,
            status=status,
            mode=run.mode if run else None,
            phase=progress.get("phase"),
            progress=progress,
            stats=stats,
            started_at=run.started_at if run else None,
            completed_at=run.completed_at if run else None,
            error=run.error if run else None,
        )


def cancel_scan(repository_id: str) -> bool:
    return JOB_MANAGER.cancel(repository_id)


def recover_interrupted_runs() -> int:
    """On startup, mark orphaned running/queued runs as interrupted."""
    with session_scope() as session:
        runs = session.scalars(
            select(AnalysisRun).where(AnalysisRun.status.in_(["queued", "running"]))
        ).all()
        for run in runs:
            run.status = "interrupted"
            run.completed_at = _now()
            run.error = "Process restarted before completion."
        # repositories stuck scanning -> partial
        repos = session.scalars(select(Repository).where(Repository.index_state == "scanning")).all()
        for repo in repos:
            repo.index_state = "partial"
        count = len(runs)
        session.commit()
        return count
