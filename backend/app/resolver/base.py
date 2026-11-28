"""Resolver types."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath

RESOLVED_LOCAL = "resolved_local"
EXTERNAL = "external"
BUILTIN = "builtin"
UNRESOLVED = "unresolved"
AMBIGUOUS = "ambiguous"
UNSUPPORTED = "unsupported"
DYNAMIC_UNRESOLVED = "dynamic_unresolved"

CONFIDENCE_CONFIRMED = "confirmed"
CONFIDENCE_INFERRED = "inferred"
CONFIDENCE_UNRESOLVED = "unresolved"

REL_IMPORTS = "imports"
REL_REEXPORTS = "reexports"
REL_DYNAMIC = "dynamic_import"
REL_TYPE_IMPORT = "type_import"


@dataclass
class FileInfo:
    relative_path: str
    language: str
    is_source: bool = True


@dataclass
class Resolution:
    status: str
    target_path: str | None = None
    reason: str | None = None
    candidates: list[str] = field(default_factory=list)
    confidence: str = CONFIDENCE_CONFIRMED
    package_name: str | None = None
    is_builtin: bool = False
    relationship_type: str = REL_IMPORTS


def norm_path(p: str) -> str:
    p = p.replace("\\", "/").strip("/")
    parts: list[str] = []
    for seg in p.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if parts:
                parts.pop()
            continue
        parts.append(seg)
    return "/".join(parts)


def posix(p: str) -> str:
    return norm_path(p)


def parent_posix(p: str) -> str:
    return norm_path(PurePosixPath(p).parent.as_posix())
