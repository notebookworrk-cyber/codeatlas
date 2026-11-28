"""Code health observations with documented methodology. No overall score."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.graph.cycles import find_cycles
from app.models.dependency import Dependency
from app.models.file import FileModel
from app.models.health import FileMetric, FunctionMetric
from app.models.import_ import ImportModel
from app.schemas.health import (
    HealthFinding,
    HealthReport,
    HealthSummary,
    LanguageMetric,
)

LARGE_FILE_LOC = 500
LARGE_FUNCTION_LINES = 100
COMPLEX_CYCLOMATIC = 10
MAX_FINDINGS = 500

METHODOLOGY = [
    "LOC counts lines in indexed text files. Binary files are excluded.",
    "Cyclomatic complexity = 1 + decision points (branches, loops, except clauses, boolean operators, comprehensions, match cases, ternaries).",
    "Nesting depth counts nested control structures relative to the enclosing function.",
    "Function length is end line minus start line plus one.",
    "Dependency count is the number of resolved local import edges touching a file (incoming + outgoing).",
    "Thresholds are descriptive conventions, not pass/fail grades; no arbitrary overall health score is produced.",
]


def build_health_report(session: Session, repository_id: str) -> HealthReport:
    files = session.scalars(select(FileModel).where(FileModel.repository_id == repository_id)).all()
    rel = {f.id: f.relative_path.replace("\\", "/") for f in files}
    metrics = {
        m.file_id: m
        for m in session.scalars(select(FileMetric).where(FileMetric.repository_id == repository_id)).all()
    }
    functions = session.scalars(select(FunctionMetric).where(FunctionMetric.repository_id == repository_id)).all()
    deps = session.scalars(select(Dependency).where(Dependency.repository_id == repository_id)).all()
    unresolved_count = int(
        session.scalar(
            select(func.count())
            .select_from(ImportModel)
            .where(
                ImportModel.repository_id == repository_id,
                ImportModel.resolution_status.in_(["unresolved", "ambiguous", "dynamic_unresolved", "unsupported"]),
            )
        )
        or 0
    )

    edges = [(rel.get(d.source_file_id, ""), rel.get(d.target_file_id, "")) for d in deps]
    cycles = find_cycles(edges)

    file_dep_counts: dict[str, int] = {}
    for d in deps:
        file_dep_counts[d.source_file_id] = file_dep_counts.get(d.source_file_id, 0) + 1
        file_dep_counts[d.target_file_id] = file_dep_counts.get(d.target_file_id, 0) + 1

    total_loc = sum(m.loc for m in metrics.values())
    function_count = sum(m.function_count for m in metrics.values())
    class_count = sum(m.class_count for m in metrics.values())
    lengths = [m.length for m in functions]
    avg_len = round(sum(lengths) / len(lengths), 1) if lengths else 0.0

    lang_map: dict[str, list[int]] = {}
    for f in files:
        lang = f.language or "unknown"
        entry = lang_map.setdefault(lang, [0, 0])
        entry[0] += 1
        if f.is_source:
            entry[1] += 1
    languages = [
        LanguageMetric(language=lang, files=counts[0], source_files=counts[1])
        for lang, counts in sorted(lang_map.items(), key=lambda kv: kv[1][0], reverse=True)
    ]

    findings: list[HealthFinding] = []
    for m in metrics.values():
        path = rel.get(m.file_id, "")
        if m.loc > LARGE_FILE_LOC:
            findings.append(
                HealthFinding(type="large_file", severity="info", file_id=m.file_id, path=path, line=None,
                              message=f"{m.loc} lines exceeds the descriptive threshold of {LARGE_FILE_LOC}.", value=m.loc)
            )

    for fn in functions:
        path = rel.get(fn.file_id, "")
        if fn.length > LARGE_FUNCTION_LINES:
            findings.append(
                HealthFinding(type="large_function", severity="info", file_id=fn.file_id, path=path, line=fn.start_line,
                              message=f"{fn.name} spans {fn.length} lines.", value=fn.length, evidence=fn.qualified_name)
            )
        if fn.cyclomatic > COMPLEX_CYCLOMATIC:
            findings.append(
                HealthFinding(type="complex_function", severity="info", file_id=fn.file_id, path=path, line=fn.start_line,
                              message=f"{fn.name} cyclomatic complexity is {fn.cyclomatic} (decision points + 1).",
                              value=fn.cyclomatic, evidence=fn.qualified_name)
            )

    for cycle in cycles:
        findings.append(
            HealthFinding(type="circular_dependency", severity="info", file_id=None, path=cycle[0], line=None,
                          message=f"Circular dependency group: {' → '.join(cycle)}.", value=len(cycle))
        )

    unresolved_rows = session.scalars(
        select(ImportModel)
        .where(ImportModel.repository_id == repository_id, ImportModel.resolution_status.in_(["unresolved", "ambiguous", "dynamic_unresolved", "unsupported"]))
        .limit(MAX_FINDINGS)
    ).all()
    for row in unresolved_rows:
        findings.append(
            HealthFinding(type="unresolved_import", severity="info", file_id=row.source_file_id,
                          path=rel.get(row.source_file_id, ""), line=row.line,
                          message=f"Import '{row.raw_specifier}' is {row.resolution_status}: {row.resolution_reason or 'no local target'}.",
                          evidence=row.evidence_text)
        )

    hotspots = [
        HealthFinding(
            type="dependency_hotspot", severity="info", file_id=fid, path=rel.get(fid, ""), line=None,
            message=f"{count} resolved dependency edges touch this module.", value=count,
        )
        for fid, count in sorted(file_dep_counts.items(), key=lambda kv: kv[1], reverse=True)[:20]
        if count >= 5
    ]

    truncated = len(findings) > MAX_FINDINGS
    findings = findings[:MAX_FINDINGS]

    summary = HealthSummary(
        repository_id=repository_id,
        file_count=len(files),
        source_file_count=sum(1 for f in files if f.is_source),
        total_loc=total_loc,
        function_count=function_count,
        class_count=class_count,
        average_function_length=avg_len,
        import_count=sum(m.import_count for m in metrics.values()),
        dependency_count=len(deps),
        unresolved_imports=unresolved_count,
        cycle_count=len(cycles),
        large_files=sum(1 for m in metrics.values() if m.loc > LARGE_FILE_LOC),
        large_functions=sum(1 for m in functions if m.length > LARGE_FUNCTION_LINES),
        complex_functions=sum(1 for m in functions if m.cyclomatic > COMPLEX_CYCLOMATIC),
    )

    return HealthReport(
        repository_id=repository_id,
        summary=summary,
        languages=languages,
        hotspots=hotspots,
        findings=findings,
        methodology=METHODOLOGY,
        truncated=truncated,
    )
