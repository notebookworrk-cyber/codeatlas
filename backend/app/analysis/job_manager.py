"""In-process background job manager with cancellation and event streaming."""

from __future__ import annotations

import queue
import threading
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ScanJob:
    id: str
    repository_id: str
    cancel_event: threading.Event = field(default_factory=threading.Event)
    queue: queue.Queue[dict[str, Any]] = field(default_factory=queue.Queue)
    status: str = "queued"
    finished: bool = False

    def emit(self, event: str, data: dict[str, Any] | None = None) -> None:
        self.queue.put({"event": event, "data": data or {}})


class JobManager:
    """One active scan per repository; single global write-heavy job slot."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active: dict[str, ScanJob] = {}

    def active_job(self, repository_id: str) -> ScanJob | None:
        with self._lock:
            return self._active.get(repository_id)

    def start(self, job: ScanJob) -> None:
        with self._lock:
            self._active[job.repository_id] = job

    def finish(self, repository_id: str) -> None:
        with self._lock:
            self._active.pop(repository_id, None)

    def cancel(self, repository_id: str) -> bool:
        with self._lock:
            job = self._active.get(repository_id)
            if job is None:
                return False
            job.cancel_event.set()
            return True

    def any_active(self) -> bool:
        with self._lock:
            return bool(self._active)


JOB_MANAGER = JobManager()
