"""File classification: language, extension, source vs config, binary."""

from __future__ import annotations

from pathlib import PurePosixPath

# V1 supported parsing languages (scanning recognizes more).
SUPPORTED_LANGUAGES: frozenset[str] = frozenset(
    {"python", "javascript", "jsx", "typescript", "tsx"}
)

LANGUAGE_BY_EXTENSION: dict[str, str] = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "jsx",
    ".ts": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".tsx": "tsx",
    # recognized but not parsed in V1
    ".json": "json",
    ".md": "markdown",
    ".markdown": "markdown",
    ".txt": "text",
    ".html": "html",
    ".css": "css",
    ".scss": "scss",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".xml": "xml",
    ".sh": "shell",
    ".ps1": "powershell",
    ".java": "java",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".cc": "cpp",
    ".go": "go",
    ".rs": "rust",
    ".cs": "csharp",
    ".rb": "ruby",
    ".php": "php",
    ".sql": "sql",
}

SOURCE_EXTENSIONS: frozenset[str] = frozenset(
    {".py", ".pyi", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx"}
)

# Languages that are source code but not parsed in V1. Used for honest
# "unsupported" reporting instead of hiding them as non-source files.
CODE_LANGUAGES: frozenset[str] = frozenset(
    {
        "python", "javascript", "jsx", "typescript", "tsx", "java", "c", "cpp",
        "go", "rust", "csharp", "ruby", "php", "shell", "powershell", "sql",
    }
)


def is_code_language(language: str | None) -> bool:
    return language in CODE_LANGUAGES


# Sample size for binary detection.
_BINARY_SAMPLE = 8192


def classify_extension(filename: str) -> tuple[str, str | None, bool]:
    """Return (language, extension, is_source). language 'unknown' if unrecognized."""
    posix = PurePosixPath(filename)
    suffix = posix.suffix.lower()
    name_lower = posix.name.lower()

    # Special filenames
    if name_lower in {"dockerfile", "containerfile"}:
        return ("dockerfile", suffix or None, False)
    if name_lower.endswith(".d.ts"):
        return ("typescript", ".ts", True)

    language = LANGUAGE_BY_EXTENSION.get(suffix, "unknown")
    is_source = suffix in SOURCE_EXTENSIONS
    return (language, suffix or None, is_source)


def is_binary_path(path: str) -> bool:
    """Read a bounded sample and check for NUL bytes. Conservative on error."""
    try:
        with open(path, "rb") as handle:
            sample = handle.read(_BINARY_SAMPLE)
    except OSError:
        return True
    return b"\x00" in sample
