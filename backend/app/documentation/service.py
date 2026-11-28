"""Build a documentation model from stored analysis evidence."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis.health_service import build_health_report
from app.graph.cycles import find_cycles
from app.models.analysis_run import AnalysisRun
from app.models.dependency import Dependency
from app.models.external_dependency import ExternalDependency
from app.models.file import FileModel
from app.models.import_ import ImportModel
from app.models.repository import Repository
from app.models.symbol import Symbol
from app.schemas.documentation import (
    DocDependency,
    DocHealth,
    DocModule,
    DocProject,
    DocSymbol,
    Documentation,
)

LIMITATIONS = [
    "Static analysis only; dynamic imports, reflection, runtime dependency injection and generated modules may be missed.",
    "Unresolved imports are reported but never represented as dependency edges.",
    "Language detection does not imply parsing support; unsupported files are classified, not parsed.",
]


def build_document(session: Session, repository_id: str) -> Documentation:
    repo = session.get(Repository, repository_id)
    if repo is None:
        raise ValueError(f"Repository {repository_id} not found")

    files = session.scalars(select(FileModel).where(FileModel.repository_id == repository_id).order_by(FileModel.relative_path)).all()
    path_of = {f.id: f.relative_path.replace("\\", "/") for f in files}
    symbols = session.scalars(select(Symbol).join(FileModel, FileModel.id == Symbol.file_id).where(FileModel.repository_id == repository_id)).all()
    imports = session.scalars(select(ImportModel).where(ImportModel.repository_id == repository_id)).all()
    deps = session.scalars(select(Dependency).where(Dependency.repository_id == repository_id)).all()
    externals = session.scalars(select(ExternalDependency).where(ExternalDependency.repository_id == repository_id)).all()
    latest = session.scalars(
        select(AnalysisRun).where(AnalysisRun.repository_id == repository_id).order_by(AnalysisRun.started_at.desc())
    ).first()

    by_file_symbols: dict[str, list[Symbol]] = defaultdict(list)
    for sym in symbols:
        by_file_symbols[sym.file_id].append(sym)

    by_file_imports: dict[str, list[str]] = defaultdict(list)
    for i in imports:
        by_file_imports[i.source_file_id].append(i.raw_specifier)

    direct: dict[str, list[str]] = defaultdict(list)
    reverse: dict[str, list[str]] = defaultdict(list)
    for d in deps:
        s, t = path_of.get(d.source_file_id, ""), path_of.get(d.target_file_id, "")
        direct[s].append(t)
        reverse[t].append(s)

    modules = [
        DocModule(
            path=path_of[f.id],
            language=f.language,
            parse_status=f.parse_status,
            symbols=[
                DocSymbol(
                    name=s.name,
                    symbol_type=s.symbol_type,
                    start_line=s.start_line,
                    end_line=s.end_line,
                    is_exported=s.is_exported,
                )
                for s in sorted(by_file_symbols.get(f.id, []), key=lambda x: x.start_line)
            ],
            imports=sorted(set(by_file_imports.get(f.id, []))),
            exports=sorted({s.name for s in by_file_symbols.get(f.id, []) if s.is_exported}),
            direct_dependencies=sorted(set(direct.get(path_of[f.id], []))),
            reverse_dependencies=sorted(set(reverse.get(path_of[f.id], []))),
        )
        for f in files
    ]

    languages: dict[str, int] = defaultdict(int)
    for f in files:
        languages[f.language or "unknown"] += 1

    packages: dict[str, int] = defaultdict(int)
    for e in externals:
        packages[e.package_name] += 1

    edges = [(path_of.get(d.source_file_id, ""), path_of.get(d.target_file_id, "")) for d in deps]
    cycles = find_cycles(edges)

    health = build_health_report(session, repository_id)
    doc_health = DocHealth(
        total_loc=health.summary.total_loc,
        function_count=health.summary.function_count,
        class_count=health.summary.class_count,
        cycle_count=health.summary.cycle_count,
        unresolved_imports=health.summary.unresolved_imports,
        dependency_hotspots=[h.path for h in health.hotspots[:10]],
    )

    project = DocProject(
        name=repo.name,
        root_path=repo.root_path,
        file_count=len(files),
        source_file_count=sum(1 for f in files if f.is_source),
        languages=dict(sorted(languages.items())),
        generated_at=datetime.now(UTC).isoformat(),
        analysis_run=latest.id if latest else None,
    )

    return Documentation(
        repository_id=repository_id,
        project=project,
        modules=modules,
        dependencies=[
            DocDependency(
                source=path_of.get(d.source_file_id, ""),
                target=path_of.get(d.target_file_id, ""),
                relationship_type=d.relationship_type,
                line=d.line,
                evidence=d.evidence_text or None,
            )
            for d in deps
        ],
        external_packages=dict(sorted(packages.items())),
        cycles=cycles,
        health=doc_health,
        limitations=LIMITATIONS + health.methodology[:2],
    )
