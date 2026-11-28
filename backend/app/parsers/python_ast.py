"""Python language adapter using the stdlib `ast` module."""

from __future__ import annotations

import ast

from app.parsers.base import (
    PARSE_STATUS_ERROR,
    PARSE_STATUS_OK,
    ImportInfo,
    ParseResult,
    SymbolInfo,
)

ADAPTER_NAME = "python-ast"


def _collect_all_exports(tree: ast.AST) -> set[str]:
    exports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if (
                    isinstance(target, ast.Name)
                    and target.id == "__all__"
                    and isinstance(node.value, (ast.List, ast.Tuple))
                ):
                    for elt in node.value.elts:
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                            exports.add(elt.value)
    return exports


class PythonAstAdapter:
    language = "python"
    adapter_name = ADAPTER_NAME
    extensions = (".py", ".pyi")

    def parse(self, *, path: str, text: str) -> ParseResult:
        result = ParseResult(language="python", adapter=ADAPTER_NAME)
        try:
            tree = ast.parse(text, filename=path)
        except SyntaxError as exc:
            result.parse_status = PARSE_STATUS_ERROR
            result.parse_errors = [f"SyntaxError: {exc.msg} (line {exc.lineno}, col {exc.offset})"]
            return result
        except ValueError as exc:
            result.parse_status = PARSE_STATUS_ERROR
            result.parse_errors = [f"ValueError: {exc}"]
            return result

        exported_all = _collect_all_exports(tree)
        symbols: list[SymbolInfo] = []
        imports: list[ImportInfo] = []

        module_qual = _module_qualname(path)
        # module-level symbol
        symbols.append(
            SymbolInfo(
                name=module_qual.rsplit(".", 1)[-1] or module_qual,
                qualified_name=module_qual,
                symbol_type="module",
                start_line=1,
                end_line=max(1, _end_line(tree)),
                is_exported=True,
            )
        )

        self._visit(tree, parent_qual=module_qual, symbols=symbols, imports=imports, text=text, exported_all=exported_all)

        result.symbols = symbols
        result.imports = imports
        result.parse_status = PARSE_STATUS_OK
        return result

    def _visit(
        self,
        node: ast.AST,
        *,
        parent_qual: str,
        symbols: list[SymbolInfo],
        imports: list[ImportInfo],
        text: str,
        exported_all: set[str],
    ) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = child.name
                qual = f"{parent_qual}.{name}" if parent_qual else name
                if isinstance(child, ast.ClassDef):
                    sym_type = "class"
                elif isinstance(child, ast.AsyncFunctionDef):
                    sym_type = "async_function"
                else:
                    sym_type = "function"
                # methods inside classes
                if isinstance(child, ast.ClassDef):
                    pass
                elif parent_qual and parent_qual.rsplit(".", 1)[-1][:1].isupper():
                    sym_type = "method"

                decorators: list[str] = []
                for d in child.decorator_list:
                    try:
                        decorators.append(ast.unparse(d))
                    except Exception:  # noqa: BLE001
                        decorators.append(getattr(d, "id", "<decorator>"))

                is_exported = not name.startswith("_") or name in exported_all
                visibility = "private" if name.startswith("_") and not name.startswith("__") else "public"
                if name.startswith("__") and name.endswith("__"):
                    visibility = "public"

                symbols.append(
                    SymbolInfo(
                        name=name,
                        qualified_name=qual,
                        symbol_type=sym_type,
                        start_line=child.lineno,
                        end_line=child.end_lineno or child.lineno,
                        parent_qualified_name=parent_qual or None,
                        is_exported=is_exported,
                        visibility=visibility,
                        decorators=decorators,
                    )
                )
                self._visit(
                    child,
                    parent_qual=qual,
                    symbols=symbols,
                    imports=imports,
                    text=text,
                    exported_all=exported_all,
                )
            else:
                self._collect_imports(child, imports, text)
                self._visit(
                    child,
                    parent_qual=parent_qual,
                    symbols=symbols,
                    imports=imports,
                    text=text,
                    exported_all=exported_all,
                )

    def _collect_imports(self, node: ast.AST, imports: list[ImportInfo], text: str) -> None:
        if isinstance(node, ast.Import):
            line = node.lineno
            col = node.col_offset
            evidence = _line_text(text, line)
            for alias in node.names:
                imports.append(
                    ImportInfo(
                        raw_specifier=alias.name,
                        imported_names=[],
                        alias=alias.asname,
                        import_kind="python_import",
                        line=line,
                        column=col,
                        evidence_text=evidence,
                        adapter=ADAPTER_NAME,
                        is_relative=False,
                        module=alias.name,
                        level=0,
                    )
                )
        elif isinstance(node, ast.ImportFrom):
            line = node.lineno
            col = node.col_offset
            evidence = _line_text(text, line)
            level = node.level or 0
            module = node.module or ""
            spec = ("." * level) + module
            names = [a.name for a in node.names]
            # one import record per alias? Python syntax is one statement; store names together
            imports.append(
                ImportInfo(
                    raw_specifier=spec,
                    imported_names=names,
                    alias=None,
                    import_kind="python_from",
                    line=line,
                    column=col,
                    evidence_text=evidence,
                    adapter=ADAPTER_NAME,
                    is_relative=level > 0,
                    module=module or None,
                    level=level,
                )
            )


def _line_text(text: str, line: int) -> str:
    lines = text.splitlines()
    if 1 <= line <= len(lines):
        return lines[line - 1].strip()
    return ""


def _end_line(node: ast.AST) -> int:
    end = 1
    for child in ast.walk(node):
        if hasattr(child, "end_lineno") and child.end_lineno:
            end = max(end, child.end_lineno)
    return end


def _module_qualname(path: str) -> str:
    norm = path.replace("\\", "/").lstrip("./").rstrip("/")
    base = norm.rsplit("/", 1)[-1]
    for suffix in (".py", ".pyi"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    if base == "__init__":
        parts = norm.rsplit("/", 1)
        if len(parts) == 2:
            return parts[0].rsplit("/", 1)[-1]
        return "__init__"
    return base
