"""Incremental analysis planning."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from app.models.file import FileModel


@dataclass
class AnalysisPlan:
    files_to_parse: list[FileModel] = field(default_factory=list)
    unchanged_files: list[FileModel] = field(default_factory=list)
    unsupported: list[FileModel] = field(default_factory=list)
    skipped: list[FileModel] = field(default_factory=list)
    mode: str = "full"

    @property
    def changed_ids(self) -> set[str]:
        return {f.id for f in self.files_to_parse} | {f.id for f in self.unsupported + self.skipped}


def build_plan(all_files: Sequence[FileModel], *, mode: str = "full") -> AnalysisPlan:
    """Select only files whose content, language or parser state changed.

    Import resolution is always rebuilt for the whole repository in a later
    stage, because adding or deleting one file can change another file's
    resolution.
    """
    from app.analysis.analysis_service import SUPPORTED

    plan = AnalysisPlan(mode=mode)
    for f in all_files:
        if f.is_binary or f.language not in SUPPORTED or not f.is_source:
            if f.language and f.language not in SUPPORTED and not f.is_binary:
                plan.unsupported.append(f)
            else:
                plan.skipped.append(f)
            continue
        if mode == "full" or (
            f.analysis_state in {"pending", "stale"}
            or f.analyzed_content_hash != f.content_hash
            or not f.parser_version
        ):
            plan.files_to_parse.append(f)
        else:
            plan.unchanged_files.append(f)
    return plan
