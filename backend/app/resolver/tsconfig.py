"""tsconfig/jsconfig reading (JSONC tolerant)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from app.resolver.base import norm_path

_TRAILING_COMMA = re.compile(r",(\s*[}\]])")


def _strip_jsonc(text: str) -> str:
    # remove // line comments and /* */ block comments (naive, sufficient for tsconfig)
    out_lines = []
    for line in text.splitlines():
        if "//" in line:
            # don't strip inside strings; conservative for tsconfig keys
            idx = line.find("//")
            line = line[:idx]
        out_lines.append(line)
    body = "\n".join(out_lines)
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    return _TRAILING_COMMA.sub(r"\1", body)


@dataclass
class TsConfig:
    base_url: str = ""
    paths: dict[str, list[str]] = field(default_factory=dict)
    source_root: str = ""

    def resolve_alias(self, specifier: str) -> list[str]:
        """Apply tsconfig `paths` + baseUrl. Return candidate paths (repo-relative)."""
        candidates: list[str] = []
        for pattern, targets in self.paths.items():
            if pattern == specifier:
                for t in targets:
                    candidates.append(self._join(t, ""))
            elif pattern.endswith("/*"):
                prefix = pattern[:-1]
                if specifier.startswith(prefix):
                    rest = specifier[len(prefix):]
                    for t in targets:
                        candidates.append(self._join(t, rest))
        # baseUrl fallback
        if self.base_url:
            candidates.append(norm_path(f"{norm_path(self.base_url)}/{specifier}"))
        return [c for c in candidates if c]

    def _join(self, target: str, rest: str) -> str:
        base = norm_path(f"{norm_path(self.source_root)}/{norm_path(self.base_url)}".strip("/"))
        target = norm_path(target)
        if "*" in target:
            target = target.replace("*", rest)
        elif rest:
            target = norm_path(f"{target}/{rest}")
        if target.startswith("/"):
            return target.lstrip("/")
        return norm_path(f"{base}/{target}") if base else target


def read_tsconfig(root: Path) -> TsConfig:
    """Read tsconfig.json or jsconfig.json from repo root (and `extends` shallowly)."""
    for name in ("tsconfig.json", "jsconfig.json"):
        path = root / name
        if path.exists():
            try:
                raw = _strip_jsonc(path.read_text(encoding="utf-8", errors="replace"))
                data = json.loads(raw)
            except (OSError, json.JSONDecodeError):
                return TsConfig()
            compiler = data.get("compilerOptions", {}) or {}
            cfg = TsConfig(
                base_url=str(compiler.get("baseUrl", "") or "").strip("/"),
                paths={k: [str(v) for v in vals] for k, vals in (compiler.get("paths", {}) or {}).items()},
                source_root="",
            )
            # `extends`
            extends = data.get("extends")
            if isinstance(extends, str) and not extends.startswith("@"):
                ext_path = (root / extends).with_suffix(".json") if not extends.endswith(".json") else root / extends
                if ext_path.exists():
                    try:
                        ext_raw = _strip_jsonc(ext_path.read_text(encoding="utf-8", errors="replace"))
                        ext_data = json.loads(ext_raw)
                        ext_compiler = ext_data.get("compilerOptions", {}) or {}
                        cfg.base_url = cfg.base_url or str(ext_compiler.get("baseUrl", "") or "").strip("/")
                        merged_paths = {k: [str(v) for v in vals] for k, vals in (ext_compiler.get("paths", {}) or {}).items()}
                        merged_paths.update(cfg.paths)
                        cfg.paths = merged_paths
                    except (OSError, json.JSONDecodeError):
                        pass
            return cfg
    return TsConfig()
