"""Resolver types and outcomes.

Statuses describe what was established; confidence describes how strongly.
They are deliberately separate so that an unresolved import never masquerades
as a confirmed relationship.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath

RESOLVED_LOCAL = "resolved_local"
EXTERNAL_DECLARED = "external_declared"
STANDARD_LIBRARY = "standard_library"
UNRESOLVED = "unresolved"
AMBIGUOUS = "ambiguous"
UNSUPPORTED = "unsupported"
DYNAMIC_UNRESOLVED = "dynamic_unresolved"

# Legacy labels kept only for reading old analysis rows.
LEGACY_EXTERNAL = "external"
LEGACY_BUILTIN = "builtin"

CONFIDENCE_CONFIRMED = "confirmed"
CONFIDENCE_INFERRED = "inferred"
CONFIDENCE_UNRESOLVED = "unresolved"

REL_IMPORTS = "imports"
REL_REEXPORTS = "reexports"
REL_DYNAMIC = "dynamic_import"
REL_TYPE_IMPORT = "type_import"

METHOD_RELATIVE = "relative"
METHOD_SOURCE_ROOT = "source_root"
METHOD_PACKAGE_INIT = "package_init"
METHOD_TSCONFIG_PATHS = "tsconfig_paths"
METHOD_TSCONFIG_BASEURL = "tsconfig_baseurl"
METHOD_WORKSPACE_PACKAGE = "workspace_package"
METHOD_STDLIB = "stdlib"
METHOD_MANIFEST = "manifest"
METHOD_DYNAMIC = "dynamic"
METHOD_NONE = "none"


@dataclass
class FileInfo:
    relative_path: str
    language: str
    is_source: bool = True


@dataclass
class Resolution:
    status: str
    target_path: str | None = None
    target_paths: list[str] = field(default_factory=list)
    reason: str | None = None
    candidates: list[str] = field(default_factory=list)
    confidence: str = CONFIDENCE_CONFIRMED
    package_name: str | None = None
    is_builtin: bool = False
    relationship_type: str = REL_IMPORTS
    resolution_method: str = METHOD_NONE
    declared_in: str | None = None

    @property
    def primary_target(self) -> str | None:
        return self.target_path or (self.target_paths[0] if self.target_paths else None)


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


def escapes_root(p: str) -> bool:
    """True when a POSIX-ish relative path would climb above the repository root."""
    depth = 0
    for seg in p.replace("\\", "/").split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            depth -= 1
            if depth < 0:
                return True
        else:
            depth += 1
    return False
