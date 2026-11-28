"""Exclusion rules: defaults + .gitignore + .codeatlasignore + user patterns."""

from __future__ import annotations

from pathlib import Path

from pathspec import GitIgnoreSpec

from app.config import DEFAULT_EXCLUDED_DIRS

CODEATLAS_IGNORE_FILE = ".codeatlasignore"
GITIGNORE_FILE = ".gitignore"

# Files never indexed regardless.
ALWAYS_IGNORED_FILES: frozenset[str] = frozenset(
    {".codeatlas", ".codeatlasignore", ".DS_Store", "Thumbs.db"}
)

# Application data directory name never indexed.
_ALWAYS_IGNORED_DIRS: frozenset[str] = frozenset({".codeatlas", ".git"})


def _read_lines(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    lines = [ln.strip("\n").rstrip("\r") for ln in text.splitlines()]
    return [ln for ln in lines if ln and not ln.startswith("#")]


class IgnoreRules:
    """Match repository-relative paths against exclusion patterns."""

    def __init__(
        self,
        root: Path,
        *,
        extra_exclusions: list[str] | None = None,
        use_gitignore: bool = True,
    ) -> None:
        self.root = root
        self.default_dirs = set(DEFAULT_EXCLUDED_DIRS) | set(_ALWAYS_IGNORED_DIRS)
        self.extra = list(extra_exclusions or [])

        patterns: list[str] = []
        # Convert default excluded dir names to gitwildmatch patterns.
        for d in sorted(self.default_dirs):
            patterns.append(f"{d}/")
            patterns.append(f"**/{d}/")
        for d in sorted(self.default_dirs):
            patterns.append(f"**/{d}/**")

        if use_gitignore:
            patterns.extend(_read_lines(root / GITIGNORE_FILE))
        patterns.extend(_read_lines(root / CODEATLAS_IGNORE_FILE))
        patterns.extend(self.extra)

        try:
            self.spec = GitIgnoreSpec.from_lines(patterns)
        except Exception:  # noqa: BLE001 - be forgiving of malformed user patterns
            safe = [p for p in patterns if p.startswith(("**", "!")) or "/" not in p or p.endswith("/")]
            try:
                self.spec = GitIgnoreSpec.from_lines(safe)
            except Exception:  # noqa: BLE001
                self.spec = GitIgnoreSpec.from_lines(
                    [f"{d}/" for d in sorted(self.default_dirs)]
                )

    def is_excluded_dir(self, rel_dir: str) -> bool:
        """rel_dir is repo-relative posix path, no trailing slash. '' = root."""
        if not rel_dir:
            return False
        name = rel_dir.rsplit("/", 1)[-1]
        if name in self.default_dirs:
            return True
        if name in _ALWAYS_IGNORED_DIRS:
            return True
        # gitwildmatch for directory
        return bool(self.spec.match_file(rel_dir + "/")) or bool(self.spec.match_file(rel_dir))

    def is_excluded_file(self, rel_file: str) -> bool:
        name = rel_file.rsplit("/", 1)[-1]
        if name in ALWAYS_IGNORED_FILES:
            return True
        return bool(self.spec.match_file(rel_file))

    def excluded_patterns_summary(self) -> list[str]:
        return sorted(self.default_dirs | set(self.extra))
