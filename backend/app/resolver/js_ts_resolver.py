"""JavaScript / TypeScript module resolution.

Only statically visible specifiers are resolved. Bare imports become external
only with manifest evidence; local workspace packages use their declared entry
points and respect ``exports`` restrictions.
"""

from __future__ import annotations

from typing import Any

from app.analysis.manifests import ManifestIndex
from app.resolver.base import (
    CONFIDENCE_CONFIRMED,
    CONFIDENCE_INFERRED,
    CONFIDENCE_UNRESOLVED,
    DYNAMIC_UNRESOLVED,
    EXTERNAL_DECLARED,
    METHOD_MANIFEST,
    METHOD_NONE,
    METHOD_RELATIVE,
    METHOD_STDLIB,
    METHOD_WORKSPACE_PACKAGE,
    RESOLVED_LOCAL,
    STANDARD_LIBRARY,
    UNRESOLVED,
    FileInfo,
    Resolution,
    escapes_root,
    norm_path,
    parent_posix,
)
from app.resolver.tsconfig import TsConfig, TsConfigIndex

EXTENSIONS = [".ts", ".tsx", ".d.ts", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts", ".json"]
INDEX_NAMES = ["index.ts", "index.tsx", "index.d.ts", "index.js", "index.jsx", "index.mjs", "index.cjs"]

NODE_BUILTINS = frozenset(
    {
        "assert", "async_hooks", "buffer", "child_process", "cluster", "console", "constants",
        "crypto", "dgram", "diagnostics_channel", "dns", "domain", "events", "fs", "http",
        "http2", "https", "inspector", "module", "net", "os", "path", "perf_hooks", "process",
        "punycode", "querystring", "readline", "repl", "sea", "sqlite", "stream",
        "string_decoder", "sys", "test", "timers", "tls", "trace_events", "tty", "url", "util",
        "v8", "vm", "wasi", "worker_threads", "zlib",
    }
)

_EXPORT_CONDITIONS = ("types", "import", "default", "module", "require", "node", "browser", "deno")


def _try_file(candidate: str, files: dict[str, FileInfo]) -> str | None:
    candidate = norm_path(candidate)
    if candidate in files:
        return candidate
    for ext in EXTENSIONS:
        match = candidate + ext
        if match in files:
            return match
    for index in INDEX_NAMES:
        match = norm_path(f"{candidate}/{index}")
        if match in files:
            return match
    return None


def _is_relative(spec: str) -> bool:
    return spec.startswith(".")


def _package_name(spec: str) -> str:
    if spec.startswith("node:"):
        return spec
    if spec.startswith("@"):
        parts = spec.split("/")
        return "/".join(parts[:2]) if len(parts) >= 2 else spec
    return spec.split("/", 1)[0]


def _builtin_name(spec: str) -> str | None:
    if spec.startswith("node:"):
        return spec[len("node:") :]
    name = _package_name(spec)
    return name if name in NODE_BUILTINS else None


def _clean_relative_path(value: str) -> str | None:
    value = value.replace("\\", "/").strip()
    value = value[2:] if value.startswith("./") else value
    value = value.lstrip("/")
    if escapes_root(value) or not value:
        return None
    return norm_path(value)


def _export_targets(value: Any, type_only: bool) -> list[str]:
    """All export targets in preference order, so a missing types entry can fall back."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        result: list[str] = []
        for item in value:
            result.extend(_export_targets(item, type_only))
        return result
    if isinstance(value, dict):
        result = []
        keys = ("types", "import", "default", "module", "require", "node", "browser") if type_only else _EXPORT_CONDITIONS
        for key in [*keys, *[k for k in value if k not in keys]]:
            if key in value:
                result.extend(_export_targets(value[key], type_only))
        return result
    return []


def _resolve_export(
    exports: Any,
    subpath: str,
    *,
    type_only: bool,
) -> str | None:
    if isinstance(exports, str):
        return exports if subpath in {"", ".", "./"} else None
    if isinstance(exports, list):
        for item in exports:
            found = _resolve_export(item, subpath, type_only=type_only)
            if found:
                return found
        return None
    if not isinstance(exports, dict):
        return None
    key = "." if subpath in {"", "./"} else f"./{subpath.lstrip('/')}"
    if key in exports:
        targets = _export_targets(exports[key], type_only)
        return targets[0] if targets else None
    for pattern, value in exports.items():
        if not isinstance(pattern, str) or "*" not in pattern:
            continue
        prefix, suffix = pattern.split("*", 1)
        if key.startswith(prefix) and key.endswith(suffix):
            captured = key[len(prefix) : len(key) - len(suffix) if suffix else None]
            targets = _export_targets(value, type_only)
            if targets:
                return targets[0].replace("*", captured)
    return None


def _workspace_entry(
    directory: str,
    data: dict[str, object],
    specifier: str,
    package: str,
    files: dict[str, FileInfo],
    *,
    type_only: bool,
) -> tuple[str | None, list[str]]:
    subpath = specifier[len(package) :].lstrip("/")
    candidates: list[str] = []
    exports = data.get("exports")
    if exports is not None:
        targets: list[str] = []
        if isinstance(exports, dict):
            key = "." if subpath in {"", "./"} else f"./{subpath.lstrip('/')}"
            if key in exports:
                targets = _export_targets(exports[key], type_only)
            else:
                for pattern, value in exports.items():
                    if not isinstance(pattern, str) or "*" not in pattern:
                        continue
                    prefix, suffix = pattern.split("*", 1)
                    if key.startswith(prefix) and key.endswith(suffix):
                        captured = key[len(prefix) : len(key) - len(suffix) if suffix else None]
                        targets = [t.replace("*", captured) for t in _export_targets(value, type_only)]
                        break
        elif isinstance(exports, str):
            targets = [exports]
        if not targets:
            return None, []
        for target in targets:
            clean = _clean_relative_path(target)
            if clean:
                candidates.append(norm_path(f"{directory}/{clean}"))
    else:
        field_order = ("types", "module", "main") if type_only else ("module", "main", "types")
        for field in field_order:
            value = data.get(field)
            if isinstance(value, str) and value.strip():
                clean = _clean_relative_path(value)
                if clean:
                    candidates.append(norm_path(f"{directory}/{clean}"))
        candidates.append(norm_path(directory) if directory else "")
    for candidate in candidates:
        found = _try_file(candidate, files)
        if found:
            return found, candidates
    return None, candidates


def resolve_js_ts(
    *,
    source_path: str,
    specifier: str,
    files: dict[str, FileInfo],
    tsconfig: TsConfig | TsConfigIndex | None = None,
    manifest_index: ManifestIndex | None = None,
    is_type_only: bool = False,
    is_dynamic: bool = False,
    import_kind: str = "static",
) -> Resolution:
    spec = specifier.strip()
    src = norm_path(source_path)
    src_dir = parent_posix(src)

    relationship = (
        "reexports" if import_kind == "reexport"
        else ("type_import" if is_type_only else ("dynamic_import" if is_dynamic else "imports"))
    )

    if not spec or spec == "<dynamic>":
        return Resolution(
            status=DYNAMIC_UNRESOLVED if is_dynamic else UNRESOLVED,
            confidence=CONFIDENCE_UNRESOLVED,
            reason="dynamic import specifier is not statically known",
            resolution_method=METHOD_NONE,
            relationship_type=relationship,
        )
    if spec.startswith("/") or (len(spec) > 1 and spec[1] == ":"):
        return Resolution(
            status=UNRESOLVED,
            reason="absolute filesystem specifiers are not resolved",
            resolution_method=METHOD_NONE,
            relationship_type=relationship,
        )

    builtin = _builtin_name(spec)
    if builtin is not None:
        return Resolution(
            status=STANDARD_LIBRARY,
            is_builtin=True,
            package_name=builtin,
            confidence=CONFIDENCE_CONFIRMED,
            reason="Node.js built-in module",
            resolution_method=METHOD_STDLIB,
            relationship_type=relationship,
        )

    if _is_relative(spec):
        base = norm_path(f"{src_dir}/{spec}")
        if escapes_root(base) or escapes_root(spec):
            return Resolution(
                status=UNRESOLVED,
                reason="relative import escapes repository root",
                resolution_method=METHOD_RELATIVE,
                relationship_type=relationship,
            )
        found = _try_file(base, files)
        if found:
            return Resolution(
                status=RESOLVED_LOCAL,
                target_path=found,
                confidence=CONFIDENCE_CONFIRMED,
                resolution_method=METHOD_RELATIVE,
                relationship_type=relationship,
            )
        return Resolution(
            status=UNRESOLVED,
            reason=f"relative import '{spec}' not found in indexed files",
            candidates=[base],
            confidence=CONFIDENCE_UNRESOLVED,
            resolution_method=METHOD_RELATIVE,
            relationship_type=relationship,
        )

    package = _package_name(spec)

    if manifest_index is not None:
        workspace = manifest_index.workspace(package)
        if workspace is not None:
            target, candidates = _workspace_entry(
                workspace.directory,
                workspace.data,
                spec,
                package,
                files,
                type_only=is_type_only,
            )
            if target:
                return Resolution(
                    status=RESOLVED_LOCAL,
                    target_path=target,
                    confidence=CONFIDENCE_INFERRED,
                    reason=f"resolved via workspace package {package}",
                    candidates=candidates,
                    resolution_method=METHOD_WORKSPACE_PACKAGE,
                    relationship_type=relationship,
                )
            return Resolution(
                status=UNRESOLVED,
                reason=f"workspace package '{package}' has no resolvable entry point for '{spec}'",
                candidates=candidates,
                confidence=CONFIDENCE_UNRESOLVED,
                resolution_method=METHOD_WORKSPACE_PACKAGE,
                relationship_type=relationship,
            )

    if tsconfig is not None:
        cfg = tsconfig.for_source(src) if isinstance(tsconfig, TsConfigIndex) else tsconfig
        for candidate, method in cfg.resolve_alias_detailed(spec):
            if escapes_root(candidate):
                continue
            found = _try_file(candidate, files)
            if found:
                return Resolution(
                    status=RESOLVED_LOCAL,
                    target_path=found,
                    confidence=CONFIDENCE_INFERRED,
                    reason="resolved via tsconfig paths/baseUrl",
                    candidates=[candidate],
                    resolution_method=method,
                    relationship_type=relationship,
                )

    evidence = manifest_index.js_evidence(package) if manifest_index is not None else None
    if evidence is not None:
        return Resolution(
            status=EXTERNAL_DECLARED,
            package_name=package,
            declared_in=evidence.source_path,
            confidence=CONFIDENCE_CONFIRMED,
            reason=f"declared in {evidence.source_path}",
            resolution_method=METHOD_MANIFEST,
            relationship_type=relationship,
        )
    return Resolution(
        status=UNRESOLVED,
        package_name=package,
        confidence=CONFIDENCE_UNRESOLVED,
        reason="bare specifier not declared in any package.json manifest",
        resolution_method=METHOD_NONE,
        relationship_type=relationship,
    )
