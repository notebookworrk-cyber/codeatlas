"""tsconfig/jsconfig reading and alias resolution (JSONC tolerant).

Configuration is read as data only. Every path is confined to the repository
root; an ``extends`` that escapes the repository is ignored with a warning.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from app.core.errors import AppError
from app.resolver.base import METHOD_TSCONFIG_BASEURL, METHOD_TSCONFIG_PATHS, norm_path
from app.scanner.security import safe_resolve

MAX_EXTENDS_DEPTH = 8
MAX_CONFIG_BYTES = 2 * 1024 * 1024
_TRAILING_COMMA = re.compile(r",(\s*[}\]])")


def _strip_jsonc(text: str) -> str:
    out: list[str] = []
    i = 0
    length = len(text)
    in_string = False
    escaped = False
    while i < length:
        ch = text[i]
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < length and text[i + 1] == "/":
            while i < length and text[i] not in "\r\n":
                i += 1
            continue
        if ch == "/" and i + 1 < length and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            i = length if end < 0 else end + 2
            continue
        out.append(ch)
        i += 1
    return _TRAILING_COMMA.sub(r"\1", "".join(out))


@dataclass
class TsConfig:
    base_url: str = ""
    paths: dict[str, list[str]] = field(default_factory=dict)
    config_dir: str = ""
    warnings: list[str] = field(default_factory=list)

    def resolve_alias_detailed(self, specifier: str) -> list[tuple[str, str]]:
        """Return (candidate_path, method) pairs, paths first then baseUrl."""
        candidates: list[tuple[str, str]] = []
        base = norm_path(f"{self.config_dir}/{self.base_url}")
        for pattern, targets in self.paths.items():
            rest = ""
            matched = False
            if pattern == specifier:
                matched = True
            elif pattern.endswith("/*") and specifier.startswith(pattern[:-1]):
                matched = True
                rest = specifier[len(pattern) - 1 :].lstrip("/")
            elif pattern.endswith("*") and specifier.startswith(pattern[:-1]):
                matched = True
                rest = specifier[len(pattern) - 1 :]
            if not matched:
                continue
            for target in targets:
                norm_target = norm_path(target)
                if "*" in norm_target:
                    resolved = norm_target.replace("*", rest)
                elif rest:
                    resolved = norm_path(f"{norm_target}/{rest}")
                else:
                    resolved = norm_target
                candidate = norm_path(f"{base}/{resolved}") if base else resolved
                if candidate:
                    candidates.append((candidate, METHOD_TSCONFIG_PATHS))
        if self.base_url:
            candidate = norm_path(f"{base}/{specifier}")
            if candidate:
                candidates.append((candidate, METHOD_TSCONFIG_BASEURL))
        return candidates

    def resolve_alias(self, specifier: str) -> list[str]:
        return [path for path, _ in self.resolve_alias_detailed(specifier)]


def _read_config(root: Path, relative: str) -> dict[str, object] | None:
    try:
        path = safe_resolve(root, relative)
        raw = path.read_bytes()
        if len(raw) > MAX_CONFIG_BYTES or b"\x00" in raw[:8192]:
            return None
        text = raw.decode("utf-8-sig", errors="replace")
        data = json.loads(_strip_jsonc(text))
    except (AppError, OSError, ValueError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _merge_child(parent: TsConfig, child: TsConfig) -> TsConfig:
    base_url = child.base_url or parent.base_url
    paths = dict(parent.paths)
    paths.update(child.paths)
    if child.base_url or (child.paths and not parent.base_url):
        config_dir = child.config_dir
    else:
        config_dir = parent.config_dir
    return TsConfig(
        base_url=base_url,
        paths=paths,
        config_dir=config_dir,
        warnings=[*parent.warnings, *child.warnings],
    )


def read_tsconfig(
    root: Path,
    relative: str = "tsconfig.json",
    *,
    seen: frozenset[str] = frozenset(),
    depth: int = 0,
) -> TsConfig:
    """Read one config and its local ``extends`` chain, bounded and contained."""
    if depth > MAX_EXTENDS_DEPTH or relative in seen:
        return TsConfig(warnings=["tsconfig extends chain is cyclic or too deep"])
    seen = seen | {relative}
    data = _read_config(root, relative)
    if data is None:
        return TsConfig()
    compiler = data.get("compilerOptions")
    compiler = compiler if isinstance(compiler, dict) else {}
    config_dir = PurePosixPath(relative.replace("\\", "/")).parent.as_posix()
    if config_dir == ".":
        config_dir = ""
    paths_raw = compiler.get("paths")
    paths: dict[str, list[str]] = {}
    if isinstance(paths_raw, dict):
        for key, values in paths_raw.items():
            if isinstance(values, list):
                paths[str(key)] = [str(v) for v in values]
    base_url = compiler.get("baseUrl")
    cfg = TsConfig(
        base_url=str(base_url).strip("/") if isinstance(base_url, str) else "",
        paths=paths,
        config_dir=config_dir,
    )
    extends = data.get("extends")
    candidates: list[str] = []
    if isinstance(extends, str):
        candidates.append(extends)
    elif isinstance(extends, list):
        candidates.extend(str(item) for item in extends if isinstance(item, str))
    for candidate in candidates:
        if candidate.startswith("@") or candidate.startswith(("/", "\\")):
            cfg.warnings.append(f"Skipped non-local tsconfig extends: {candidate}")
            continue
        parent_rel = candidate if candidate.endswith(".json") else f"{candidate}.json"
        parent_rel = norm_path(f"{config_dir}/{parent_rel}")
        if ".." in PurePosixPath(candidate).parts:
            cfg.warnings.append(f"Skipped out-of-scope tsconfig extends: {candidate}")
            continue
        parent = read_tsconfig(root, parent_rel, seen=seen, depth=depth + 1)
        cfg = _merge_child(parent, cfg)
    return cfg


class TsConfigIndex:
    """Nearest applicable tsconfig for each source file."""

    def __init__(self, configs: dict[str, TsConfig]) -> None:
        self.configs = configs
        self.directories = sorted(configs, key=lambda d: (d.count("/"), d))

    @classmethod
    def build(cls, root: Path, file_paths: Iterable[str]) -> TsConfigIndex:
        configs: dict[str, TsConfig] = {}
        for rel in sorted(file_paths):
            norm = rel.replace("\\", "/").strip("/")
            name = norm.rsplit("/", 1)[-1].lower()
            if name not in {"tsconfig.json", "jsconfig.json"}:
                continue
            if "node_modules" in PurePosixPath(norm).parts:
                continue
            cfg = read_tsconfig(root, norm)
            directory = PurePosixPath(norm).parent.as_posix()
            if directory == ".":
                directory = ""
            configs[directory] = cfg
        return cls(configs)

    def for_source(self, source_path: str) -> TsConfig:
        source = norm_path(source_path)
        directory = PurePosixPath(source).parent.as_posix()
        if directory == ".":
            directory = ""
        best = ""
        for candidate in self.directories:
            if (
                candidate == directory
                or not candidate
                or directory.startswith(candidate + "/")
            ) and len(candidate) >= len(best):
                best = candidate
        cfg = self.configs.get(best)
        return cfg if cfg is not None else TsConfig()
