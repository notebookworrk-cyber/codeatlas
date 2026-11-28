"""JavaScript / TypeScript module resolution."""

from __future__ import annotations

from app.resolver.base import (
    BUILTIN,
    CONFIDENCE_CONFIRMED,
    CONFIDENCE_INFERRED,
    EXTERNAL,
    RESOLVED_LOCAL,
    UNRESOLVED,
    FileInfo,
    Resolution,
    norm_path,
    parent_posix,
)
from app.resolver.tsconfig import TsConfig

# Extensions tried for local resolution, in order.
EXTENSIONS = [".ts", ".tsx", ".d.ts", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts", ".json"]
INDEX_NAMES = ["index.ts", "index.tsx", "index.d.ts", "index.js", "index.jsx", "index.mjs", "index.cjs"]

NODE_BUILTINS = frozenset(
    {
        "assert", "buffer", "child_process", "cluster", "crypto", "dgram", "dns", "events",
        "fs", "http", "http2", "https", "inspector", "module", "net", "os", "path", "perf_hooks",
        "process", "punycode", "querystring", "readline", "repl", "stream", "string_decoder",
        "sys", "timers", "tls", "tty", "url", "util", "v8", "vm", "worker_threads", "zlib",
    }
)


def _norm(p: str) -> str:
    return norm_path(p)


def _try_file(candidate: str, files: dict[str, FileInfo]) -> str | None:
    candidate = _norm(candidate)
    if candidate in files:
        return candidate
    for ext in EXTENSIONS:
        c = candidate + ext
        if c in files:
            return c
    # directory index
    for index in INDEX_NAMES:
        c = _norm(f"{candidate}/{index}")
        if c in files:
            return c
        for ext in EXTENSIONS:
            c = _norm(f"{candidate}/{index}{ext}")
            if c in files:
                return c
    return None


def _is_relative(spec: str) -> bool:
    return spec.startswith(".") or spec.startswith("/")


def _package_name(spec: str) -> str:
    s = spec
    if s.startswith("node:"):
        return s[len("node:"):]
    if s.startswith("@"):
        parts = s.split("/")
        return "/".join(parts[:2]) if len(parts) >= 2 else s
    return s.split("/", 1)[0]


def _is_builtin(spec: str) -> bool:
    if spec.startswith("node:"):
        return True
    name = _package_name(spec)
    return name in NODE_BUILTINS


def resolve_js_ts(
    *,
    source_path: str,
    specifier: str,
    files: dict[str, FileInfo],
    tsconfig: TsConfig,
    is_type_only: bool = False,
    is_dynamic: bool = False,
    import_kind: str = "static",
) -> Resolution:
    spec = specifier.strip()
    src = _norm(source_path)
    src_dir = parent_posix(src)

    if not spec or spec == "<dynamic>":
        return Resolution(status=UNRESOLVED, reason="dynamic import specifier not statically known", confidence=CONFIDENCE_INFERRED)

    relationship = (
        "reexports" if import_kind == "reexport"
        else ("type_import" if is_type_only else ("dynamic_import" if is_dynamic else "imports"))
    )

    if _is_builtin(spec):
        return Resolution(status=BUILTIN, is_builtin=True, package_name=_package_name(spec), confidence=CONFIDENCE_CONFIRMED, relationship_type=relationship)

    # relative / absolute path
    if _is_relative(spec):
        base = _norm(f"{src_dir}/{spec}") if spec.startswith(".") else _norm(spec.lstrip("/"))
        found = _try_file(base, files)
        if found:
            return Resolution(status=RESOLVED_LOCAL, target_path=found, confidence=CONFIDENCE_CONFIRMED, relationship_type=relationship)
        return Resolution(status=UNRESOLVED, reason=f"relative import '{spec}' not found in indexed files", candidates=[base], relationship_type=relationship)

    # tsconfig paths + baseUrl
    alias_candidates = tsconfig.resolve_alias(spec)
    for cand in alias_candidates:
        found = _try_file(cand, files)
        if found:
            return Resolution(status=RESOLVED_LOCAL, target_path=found, confidence=CONFIDENCE_INFERRED, reason="resolved via tsconfig paths/baseUrl", relationship_type=relationship)

    # bare specifier -> external package
    return Resolution(
        status=EXTERNAL,
        package_name=_package_name(spec),
        confidence=CONFIDENCE_CONFIRMED,
        reason="not found in repository; treated as external package",
        relationship_type=relationship,
    )
