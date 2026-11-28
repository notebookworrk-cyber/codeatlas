"""Manifest index: dependency declarations read as data only.

This module never installs, imports or executes anything from an analyzed
repository. It only reads small declaration files that are already present in
the file index. An import is called ``external_declared`` only when a matching
manifest entry is found; otherwise it stays unresolved.
"""

from __future__ import annotations

import configparser
import json
import re
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from app.core.errors import AppError
from app.scanner.security import safe_resolve

MAX_MANIFEST_FILES = 200
MAX_REQUIREMENT_INCLUDES = 16
MAX_NAME_LENGTH = 200

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*")
_SPEC_TAIL = re.compile(r"(?:[\[\(].*|[<>=!~;\s@].*)$")


@dataclass(frozen=True)
class ManifestEvidence:
    package: str
    source_path: str
    detail: str = ""


@dataclass(frozen=True)
class WorkspacePackage:
    name: str
    directory: str
    manifest_path: str
    data: dict[str, object]


@dataclass
class ManifestIndex:
    python_declared: dict[str, ManifestEvidence] = field(default_factory=dict)
    js_declared: dict[str, ManifestEvidence] = field(default_factory=dict)
    workspace_packages: dict[str, WorkspacePackage] = field(default_factory=dict)
    python_source_roots: list[str] = field(default_factory=list)
    package_manifests: dict[str, dict[str, object]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def python_evidence(self, name: str) -> ManifestEvidence | None:
        return self.python_declared.get(normalize_python_name(name))

    def js_evidence(self, name: str) -> ManifestEvidence | None:
        return self.js_declared.get(name)

    def workspace(self, name: str) -> WorkspacePackage | None:
        return self.workspace_packages.get(name)


def normalize_python_name(name: str) -> str:
    """PEP 503 style normalization for distribution names."""
    return re.sub(r"[-_.]+", "-", name.strip()).lower()


def _spec_name(spec: str) -> str | None:
    """Extract a package/distribution name from a requirement specifier."""
    raw = spec.strip()
    if not raw or raw.startswith(("#", "-", "http://", "https://", "git+", "file:")):
        return None
    # Inline comments and environment markers.
    raw = raw.split("#", 1)[0].strip()
    match = _NAME.match(raw)
    if match is None:
        return None
    name = match.group(0)
    if len(name) > MAX_NAME_LENGTH:
        return None
    return name


def _pyproject_roots(data: dict[str, object]) -> list[str]:
    roots: list[str] = []
    tool = data.get("tool")
    if not isinstance(tool, dict):
        return roots
    setuptools = tool.get("setuptools")
    if isinstance(setuptools, dict):
        package_dir = setuptools.get("package-dir")
        if isinstance(package_dir, dict):
            for value in package_dir.values():
                if isinstance(value, str) and value:
                    roots.append(value.replace("\\", "/").strip("/"))
        find = setuptools.get("packages")
        if isinstance(find, dict) and isinstance(find.get("where"), str):
            roots.append(find["where"].replace("\\", "/").strip("/"))
    poetry = tool.get("poetry")
    if isinstance(poetry, dict):
        packages = poetry.get("packages")
        if isinstance(packages, list):
            for entry in packages:
                if isinstance(entry, dict) and isinstance(entry.get("from"), str):
                    roots.append(entry["from"].replace("\\", "/").strip("/"))
    return [root for root in dict.fromkeys(roots) if root and root != "."]


def _add_python_requirement(
    index: ManifestIndex,
    spec: str,
    source_path: str,
) -> None:
    name = _spec_name(spec)
    if name is None:
        return
    key = normalize_python_name(name)
    index.python_declared.setdefault(
        key,
        ManifestEvidence(package=name, source_path=source_path, detail=spec.strip()[:300]),
    )


def _read_text(root: Path, relative: str) -> str | None:
    try:
        path = safe_resolve(root, relative)
        raw = path.read_bytes()
        if len(raw) > 2 * 1024 * 1024:
            return None
        if b"\x00" in raw[:8192]:
            return None
        return raw.decode("utf-8-sig", errors="replace")
    except (AppError, OSError, UnicodeError):
        return None


def _read_json(root: Path, relative: str) -> dict[str, object] | None:
    text = _read_text(root, relative)
    if text is None:
        return None
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _read_toml(root: Path, relative: str) -> dict[str, object] | None:
    text = _read_text(root, relative)
    if text is None:
        return None
    try:
        return tomllib.loads(text)
    except (tomllib.TOMLDecodeError, ValueError):
        return None


def _parse_requirements(
    index: ManifestIndex,
    root: Path,
    relative: str,
    *,
    depth: int = 0,
    seen: frozenset[str] = frozenset(),
) -> None:
    if depth > MAX_REQUIREMENT_INCLUDES or relative in seen:
        return
    text = _read_text(root, relative)
    if text is None:
        return
    seen = seen | {relative}
    current = PurePosixPath(relative).parent.as_posix()
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith(("-r", "--requirement")):
            parts = stripped.split(maxsplit=1)
            if len(parts) != 2:
                continue
            target = parts[1].strip().strip("\"'")
            if target.startswith(("/", "\\")) or ".." in PurePosixPath(target).parts:
                index.warnings.append(f"Skipped out-of-scope requirements include in {relative}")
                continue
            include = f"{current}/{target}" if current and current != "." else target
            _parse_requirements(index, root, include.replace("\\", "/"), depth=depth + 1, seen=seen)
            continue
        if stripped.startswith("-"):
            continue
        _add_python_requirement(index, stripped, relative)


def _parse_pyproject(index: ManifestIndex, root: Path, relative: str) -> None:
    data = _read_toml(root, relative)
    if data is None:
        return
    project = data.get("project")
    if isinstance(project, dict):
        deps = project.get("dependencies")
        if isinstance(deps, list):
            for spec in deps:
                if isinstance(spec, str):
                    _add_python_requirement(index, spec, relative)
        optional = project.get("optional-dependencies")
        if isinstance(optional, dict):
            for group in optional.values():
                if isinstance(group, list):
                    for spec in group:
                        if isinstance(spec, str):
                            _add_python_requirement(index, spec, relative)
    groups = data.get("dependency-groups")
    if isinstance(groups, dict):
        for group in groups.values():
            if isinstance(group, list):
                for spec in group:
                    if isinstance(spec, str):
                        _add_python_requirement(index, spec, relative)
    tool = data.get("tool")
    if isinstance(tool, dict):
        poetry = tool.get("poetry")
        if isinstance(poetry, dict):
            for key in (poetry.get("dependencies") or {}):
                if key.lower() != "python":
                    _add_python_requirement(index, str(key), relative)
            group_map = poetry.get("group")
            if isinstance(group_map, dict):
                for group in group_map.values():
                    if not isinstance(group, dict):
                        continue
                    for key in (group.get("dependencies") or {}):
                        if key.lower() != "python":
                            _add_python_requirement(index, str(key), relative)
    for source in _pyproject_roots(data):
        if source not in index.python_source_roots:
            index.python_source_roots.append(source)


def _parse_setup_cfg(index: ManifestIndex, root: Path, relative: str) -> None:
    text = _read_text(root, relative)
    if text is None:
        return
    parser = configparser.ConfigParser()
    try:
        parser.read_string(text)
    except configparser.Error:
        return
    if not parser.has_section("options"):
        return
    raw = parser.get("options", "install_requires", fallback="")
    for part in raw.replace(",", "\n").splitlines():
        _add_python_requirement(index, part, relative)


def _parse_pipfile(index: ManifestIndex, root: Path, relative: str) -> None:
    data = _read_toml(root, relative)
    if data is None:
        return
    for key in ("packages", "dev-packages"):
        section = data.get(key)
        if isinstance(section, dict):
            for name in section:
                _add_python_requirement(index, str(name), relative)


def _js_package_name(spec: str) -> str:
    spec = spec.strip()
    if not spec:
        return ""
    if spec.startswith("node:"):
        return spec
    if spec.startswith("@"):
        parts = spec.split("/")
        return "/".join(parts[:2]) if len(parts) >= 2 else spec
    return spec.split("/", 1)[0]


def _add_js_requirement(index: ManifestIndex, name: str, source_path: str, field: str) -> None:
    package = _js_package_name(name)
    if not package:
        return
    index.js_declared.setdefault(
        package,
        ManifestEvidence(package=package, source_path=source_path, detail=field),
    )


def _parse_package_json(index: ManifestIndex, root: Path, relative: str) -> None:
    data = _read_json(root, relative)
    if data is None:
        return
    index.package_manifests[relative] = data
    for field_name in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        section = data.get(field_name)
        if isinstance(section, dict):
            for name in section:
                _add_js_requirement(index, str(name), relative, field_name)

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        return
    directory = PurePosixPath(relative).parent.as_posix()
    if directory in {"", "."}:
        directory = ""
    if "node_modules" in PurePosixPath(directory).parts:
        return
    index.workspace_packages[name.strip()] = WorkspacePackage(
        name=name.strip(),
        directory=directory,
        manifest_path=relative,
        data=data,
    )


def build_manifest_index(root: Path, file_paths: Iterable[str]) -> ManifestIndex:
    """Build a conservative manifest index from already-indexed file paths."""
    index = ManifestIndex()
    paths = sorted({p.replace("\\", "/").strip("/") for p in file_paths if p})
    manifest_count = 0
    for rel in paths:
        name = rel.rsplit("/", 1)[-1].lower()
        directory = PurePosixPath(rel).parent.as_posix()
        top_level = directory in {"", "."}
        if "node_modules" in PurePosixPath(rel).parts:
            continue
        if name in {"package.json"}:
            if manifest_count >= MAX_MANIFEST_FILES:
                index.warnings.append("Manifest file limit reached; some package.json files were not read.")
                continue
            manifest_count += 1
            _parse_package_json(index, root, rel)
        elif top_level and (name.startswith("requirements") and name.endswith(".txt")):
            _parse_requirements(index, root, rel)
        elif top_level and name == "pyproject.toml":
            _parse_pyproject(index, root, rel)
        elif top_level and name == "setup.cfg":
            _parse_setup_cfg(index, root, rel)
        elif top_level and name == "pipfile":
            _parse_pipfile(index, root, rel)
    if "src" in {p.split("/", 1)[0] for p in paths} and "src" not in index.python_source_roots:
        index.python_source_roots.append("src")
    return index
