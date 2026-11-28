"""Analysis-only background jobs with cancellation and per-repository locking."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select

from app.analysis.analysis_service import AnalysisCancelled, analyze_repository
from app.analysis.job_manager import JOB_MANAGER, ScanJob
from app.core.errors import AppError
from app.database.engine import session_scope
from app.models.analysis_run import AnalysisRun
from app.models.file import FileModel
from app.models.repository import Repository
from app.schemas.analysis import AnalysisStatus


def _now() -> str:
    return datetime.now(UTC).isoformat()


def start_analysis(repository_id: str, *, mode: str = "incremental") -> str:
    with session_scope() as session:
        repo = session.get(Repository, repository_id)
        if repo is None:
            raise AppError("repository_not_found", "Repository not found.", status_code=404)
        count = int(
            session.scalar(
                select(func.count())
                .select_from(FileModel)
                .where(FileModel.repository_id == repository_id)
            )
            or 0
        )
        if count == 0:
            raise AppError("repository_not_indexed", "Scan the repository before analyzing it.", status_code=409)

    active = JOB_MANAGER.active_job(repository_id)
    if active is not None and not active.finished:
        raise AppError("analysis_in_progress", "A scan or analysis is already running.", status_code=409)

    run_id = str(uuid.uuid4())
    job = ScanJob(id=run_id, repository_id=repository_id, status="queued")
    with session_scope() as session:
        session.add(
            AnalysisRun(
                id=run_id,
                repository_id=repository_id,
                kind="analysis",
                mode=mode,
                status="queued",
                started_at=_now(),
                stage="FILE_SELECTION",
            )
        )
        session.commit()
    JOB_MANAGER.start(job)
    threading.Thread(
        target=_run_analysis,
        args=(job, mode),
        name=f"analysis-{repository_id}",
        daemon=True,
    ).start()
    return run_id


def _run_analysis(job: ScanJob, mode: str) -> None:
    run_id = job.id
    repo_id = job.repository_id

    def progress(update: dict[str, Any]) -> None:
        job.emit("progress", {**update, "run_id": run_id, "repository_id": repo_id})

    try:
        job.status = "running"
        _update_run(run_id, status="running", stage="FILE_SELECTION")
        job.emit("started", {"run_id": run_id, "mode": mode})
        stats = analyze_repository(
            repo_id,
            run_id=run_id,
            mode=mode,
            cancel_event=job.cancel_event,
            progress_cb=progress,
        )
        errors = int(stats.get("failed", 0)) + int(stats.get("parse_errors", 0))
        status = "completed_with_errors" if errors else "completed"
        _update_run(run_id, status=status, stats=stats, stage="COMPLETED", completed=True)
        job.status = status
        job.emit("done", {"status": status, "stats": stats})
    except AnalysisCancelled:
        _update_run(run_id, status="cancelled", stage="COMPLETED", completed=True)
        job.status = "cancelled"
        job.emit("cancelled", {"status": "cancelled"})
    except Exception as exc:  # noqa: BLE001
        message = f"{type(exc).__name__}: {exc}"
        _update_run(run_id, status="failed", error=message, stage="COMPLETED", completed=True)
        job.status = "failed"
        job.emit("error", {"message": message})
    finally:
        job.finished = True
        JOB_MANAGER.finish(repo_id)


def _update_run(
    run_id: str,
    *,
    status: str,
    stats: dict[str, Any] | None = None,
    error: str | None = None,
    stage: str | None = None,
    completed: bool = False,
) -> None:
    with session_scope() as session:
        run = session.get(AnalysisRun, run_id)
        if run is None:
            return
        run.status = status
        if stage is not None:
            run.stage = stage
        if stats is not None:
            run.stats_json = json.dumps(stats, separators=(",", ":"), ensure_ascii=False)
        if error is not None:
            run.error = error
        if completed:
            run.completed_at = _now()
        session.commit()


def analysis_status(repository_id: str) -> AnalysisStatus:
    with session_scope() as session:
        repo = session.get(Repository, repository_id)
        if repo is None:
            raise AppError("repository_not_found", "Repository not found.", status_code=404)
        run = session.scalars(
            select(AnalysisRun)
            .where(AnalysisRun.repository_id == repository_id)
            .order_by(AnalysisRun.started_at.desc())
        ).first()
        job = JOB_MANAGER.active_job(repository_id)
        live = job.status if (job is not None and not job.finished) else None
        progress: dict[str, Any] = {}
        stats: dict[str, Any] = {}
        report: dict[str, Any] = {}
        if run is not None:
            try:
                progress = json.loads(run.progress_json or "{}")
                stats = json.loads(run.stats_json or "{}")
                report = json.loads(run.report_json or "{}")
            except json.JSONDecodeError:
                pass
        return AnalysisStatus(
            run_id=run.id if run else None,
            repository_id=repository_id,
            kind=run.kind if run else None,
            mode=run.mode if run else None,
            status=live or (run.status if run else "none"),
            stage=run.stage if run else None,
            progress=progress,
            stats=stats or report,
            started_at=run.started_at if run else None,
            completed_at=run.completed_at if run else None,
            error=run.error if run else None,
        )


def cancel_analysis(repository_id: str) -> bool:
    return JOB_MANAGER.cancel(repository_id)
