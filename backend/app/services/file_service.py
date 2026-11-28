"""File listing, tree, and metadata."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import func, or_, select

from app.core.errors import AppError
from app.database.engine import session_scope
from app.models.file import FileModel
from app.scanner.security import safe_resolve
from app.schemas.file import FileOut, FilePage, SourceContent, TreeNode
from app.services.repository_service import get_repository

DEFAULT_PAGE_SIZE = 100
MAX_PAGE_SIZE = 500


def _to_out(f: FileModel) -> FileOut:
    return FileOut(
        id=f.id,
        repository_id=f.repository_id,
        relative_path=f.relative_path,
        filename=f.filename,
        extension=f.extension,
        language=f.language,
        size=f.size,
        content_hash=f.content_hash,
        parse_status=f.parse_status,
        parser_version=f.parser_version,
        analysis_state=f.analysis_state,
        is_binary=f.is_binary,
        is_source=f.is_source,
        created_at=f.created_at,
        updated_at=f.updated_at,
    )


def list_files(
    repository_id: str,
    *,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    search: str | None = None,
    language: str | None = None,
    source_only: bool = False,
) -> FilePage:
    page = max(1, page)
    page_size = max(1, min(page_size, MAX_PAGE_SIZE))
    with session_scope() as session:
        base = select(FileModel).where(FileModel.repository_id == repository_id)
        count_base = select(func.count()).select_from(FileModel).where(FileModel.repository_id == repository_id)

        conditions = []
        if search:
            needle = f"%{search.lower()}%"
            conditions.append(or_(FileModel.relative_path.ilike(needle), FileModel.filename.ilike(needle)))
        if language:
            conditions.append(FileModel.language == language)
        if source_only:
            conditions.append(FileModel.is_source.is_(True))

        for cond in conditions:
            base = base.where(cond)
            count_base = count_base.where(cond)

        total = int(session.scalar(count_base) or 0)
        rows = session.scalars(
            base.order_by(FileModel.relative_path).offset((page - 1) * page_size).limit(page_size)
        ).all()
        items = [_to_out(r) for r in rows]
        return FilePage(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            has_more=(page * page_size) < total,
        )


def get_file(repository_id: str, file_id: str) -> FileOut:
    with session_scope() as session:
        f = session.get(FileModel, file_id)
        if f is None or f.repository_id != repository_id:
            raise AppError("file_not_found", "File not found.", status_code=404)
        return _to_out(f)


def build_tree(repository_id: str) -> TreeNode:
    repo = get_repository(repository_id)
    root_name = repo.root_path.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1] or repo.name

    with session_scope() as session:
        rows = session.scalars(
            select(FileModel)
            .where(FileModel.repository_id == repository_id)
            .order_by(FileModel.relative_path)
        ).all()

    root = TreeNode(name=root_name, relative_path="", kind="directory", children=[])
    dir_map: dict[str, TreeNode] = {"": root}

    for f in rows:
        parts = f.relative_path.split("/")
        # create parent directories
        accum = ""
        parent = root
        for part in parts[:-1]:
            accum = f"{accum}/{part}".lstrip("/")
            if accum not in dir_map:
                node = TreeNode(name=part, relative_path=accum, kind="directory", children=[])
                dir_map[accum] = node
                parent.children.append(node)
            parent = dir_map[accum]
        file_node = TreeNode(
            name=parts[-1],
            relative_path=f.relative_path,
            kind="file",
            language=f.language,
            size=f.size,
            parse_status=f.parse_status,
        )
        parent.children.append(file_node)

    _sort_children(root)
    return root


def _sort_children(node: TreeNode) -> None:
    node.children.sort(key=lambda n: (0 if n.kind == "directory" else 1, n.name.lower()))
    for child in node.children:
        _sort_children(child)


def read_source(repository_id: str, file_id: str, *, max_chars: int = 1_000_000) -> SourceContent:
    repo = get_repository(repository_id)
    with session_scope() as session:
        f = session.get(FileModel, file_id)
        if f is None or f.repository_id != repository_id:
            raise AppError("file_not_found", "File not found.", status_code=404)
        if f.is_binary:
            raise AppError("binary_file", "Binary files are not shown.", status_code=415)
        relative_path = f.relative_path
        language = f.language
        size = f.size

    root = Path(repo.root_path).resolve()
    target = safe_resolve(root, relative_path)

    try:
        raw = target.read_bytes()
    except OSError as exc:
        raise AppError("unreadable_file", f"Cannot read file: {exc}", status_code=415) from exc

    truncated = len(raw) > max_chars
    raw = raw[:max_chars]

    # Decode: UTF-8 with BOM, then replacement. Document encoding.
    if raw.startswith(b"\xef\xbb\xbf"):
        text = raw[3:].decode("utf-8", errors="replace")
        encoding = "utf-8-bom"
    else:
        text = raw.decode("utf-8", errors="replace")
        encoding = "utf-8"

    line_count = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
    return SourceContent(
        file_id=file_id,
        relative_path=relative_path,
        language=language,
        size=size,
        content=text,
        truncated=truncated,
        line_count=line_count,
        encoding=encoding,
    )
