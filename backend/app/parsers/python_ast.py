"""Python language adapter using the standard library ``ast`` module.

Source is never imported or executed. Symbols keep their lexical parent so
nested definitions remain a hierarchy rather than a flat list.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import cast

from app.parsers.base import (
    PARSE_STATUS_FAILED,
    PARSE_STATUS_SUCCESS,
    ImportBinding,
    ImportInfo,
    ParseIssue,
    ParseResult,
    SymbolInfo,
)

PARSER_VERSION = "python-ast-2"


@dataclass
class _Scope:
    kind: str
    qual: str | None
    prefix: str
    type_only: bool = False


def _collect_all_exports(tree: ast.AST) -> set[str]:
    exports: set[str] = set()
    for node in ast.walk(tree):
        targets: list[ast.expr] = []
        value: ast.expr | None = None
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
            value = node.value
        elif isinstance(node, ast.AnnAssign) or (
            isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add)
        ):
            targets = [node.target]
            value = node.value
        if value is None or not isinstance(value, (ast.List, ast.Tuple, ast.Set)):
            continue
        if not any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets):
            continue
        for elt in value.elts:
            if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                exports.add(elt.value)
    return exports


def _line_text(text: str, line: int) -> str:
    lines = text.splitlines()
    if 1 <= line <= len(lines):
        return lines[line - 1].strip()
    return ""


def _unparse(node: ast.AST | None) -> str | None:
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except Exception:  # noqa: BLE001
        return None


def _visibility(name: str) -> str:
    if name.startswith("__") and name.endswith("__"):
        return "public"
    if name.startswith("_"):
        return "private"
    return "public"


def _module_name(path: str) -> str:
    norm = path.replace("\\", "/").strip("/")
    if norm.endswith(".pyi"):
        norm = norm[:-4]
    elif norm.endswith(".py"):
        norm = norm[:-3]
    parts = [p for p in norm.split("/") if p]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) if parts else "module"


class PythonAstAdapter:
    language = "python"
    adapter_name = "python-ast"
    parser_version = PARSER_VERSION
    extensions = (".py", ".pyi")

    def parse(self, *, path: str, text: str) -> ParseResult:
        result = ParseResult(
            path=path,
            language="python",
            adapter="python-ast",
            parser_version=PARSER_VERSION,
        )
        try:
            tree = ast.parse(text, filename=path)
        except SyntaxError as exc:
            result.parse_status = PARSE_STATUS_FAILED
            result.add_issue(
                ParseIssue(
                    message=f"SyntaxError: {exc.msg}",
                    line=exc.lineno or 0,
                    column=(exc.offset or 1) - 1,
                    code="syntax_error",
                )
            )
            return result
        except (ValueError, RecursionError, MemoryError) as exc:
            result.parse_status = PARSE_STATUS_FAILED
            result.add_issue(ParseIssue(message=f"{type(exc).__name__}: {exc}", code="parse_failure"))
            return result

        exported_all = _collect_all_exports(tree)
        module_qual = _module_name(path)
        result.symbols.append(
            SymbolInfo(
                name=module_qual.rsplit(".", 1)[-1] or module_qual,
                qualified_name=module_qual,
                symbol_type="module",
                start_line=1,
                end_line=max(1, getattr(tree, "end_lineno", None) or 1),
                is_exported=True,
                export_kind="module",
                metadata={"module": module_qual},
            )
        )
        self._visit_body(
            tree.body,
            scope=_Scope(kind="module", qual=None, prefix=""),
            symbols=result.symbols,
            imports=result.imports,
            text=text,
            exported_all=exported_all,
        )
        result.parse_status = PARSE_STATUS_SUCCESS
        return result

    def _visit_body(
        self,
        body: list[ast.stmt],
        *,
        scope: _Scope,
        symbols: list[SymbolInfo],
        imports: list[ImportInfo],
        text: str,
        exported_all: set[str],
    ) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._visit_function(node, scope=scope, symbols=symbols, imports=imports, text=text, exported_all=exported_all)
            elif isinstance(node, ast.ClassDef):
                self._visit_class(node, scope=scope, symbols=symbols, imports=imports, text=text, exported_all=exported_all)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                self._collect_import(node, imports, text, type_only=scope.type_only)
            elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and scope.kind in {"module", "class"}:
                self._collect_variables(node, scope=scope, symbols=symbols, text=text, exported_all=exported_all)
            else:
                self._collect_calls(node, imports, text)
                self._visit_children(node, scope=scope, symbols=symbols, imports=imports, text=text, exported_all=exported_all)

    def _visit_children(
        self,
        node: ast.AST,
        *,
        scope: _Scope,
        symbols: list[SymbolInfo],
        imports: list[ImportInfo],
        text: str,
        exported_all: set[str],
    ) -> None:
        type_only = scope.type_only or self._is_type_checking(node)
        child_scope = _Scope(scope.kind, scope.qual, scope.prefix, type_only)
        for _field, value in ast.iter_fields(node):
            if isinstance(value, list):
                statements = [item for item in value if isinstance(item, ast.stmt)]
                if statements:
                    self._visit_body(
                        statements,
                        scope=child_scope,
                        symbols=symbols,
                        imports=imports,
                        text=text,
                        exported_all=exported_all,
                    )
                for item in value:
                    if isinstance(item, ast.AST) and not isinstance(item, (ast.stmt, ast.expr)):
                        self._visit_children(
                            item,
                            scope=child_scope,
                            symbols=symbols,
                            imports=imports,
                            text=text,
                            exported_all=exported_all,
                        )
            elif isinstance(value, ast.AST) and not isinstance(value, (ast.stmt, ast.expr)):
                self._visit_children(
                    value,
                    scope=child_scope,
                    symbols=symbols,
                    imports=imports,
                    text=text,
                    exported_all=exported_all,
                )

    @staticmethod
    def _is_type_checking(node: ast.AST) -> bool:
        if not isinstance(node, ast.If):
            return False
        test = node.test
        if isinstance(test, ast.Name) and test.id == "TYPE_CHECKING":
            return True
        return isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"

    def _symbol(
        self,
        node: ast.AST,
        *,
        name: str,
        symbol_type: str,
        scope: _Scope,
        symbols: list[SymbolInfo],
        exported_all: set[str],
        metadata: dict[str, object] | None = None,
    ) -> tuple[SymbolInfo, str]:
        qual = f"{scope.prefix}.{name}" if scope.prefix else name
        decorators: list[str] = []
        for decorator in getattr(node, "decorator_list", []):
            rendered = _unparse(decorator)
            decorators.append(rendered or str(getattr(decorator, "id", "<decorator>")))
        if scope.kind == "class" and symbol_type in {"function", "async_function"}:
            symbol_type = "method" if symbol_type == "function" else "async_method"
        visibility = _visibility(name)
        exported = name in exported_all or (not name.startswith("_") and scope.kind == "module")
        export_kind = "all" if name in exported_all else ("public" if exported else "private")
        symbol = SymbolInfo(
            name=name,
            qualified_name=qual,
            symbol_type=symbol_type,
            start_line=getattr(node, "lineno", 1),
            end_line=int(cast(int, getattr(node, "end_lineno", None) or getattr(node, "lineno", 1))),
            parent_qualified_name=scope.qual,
            is_exported=exported,
            visibility=visibility,
            decorators=decorators,
            export_kind=export_kind,
            metadata=metadata or {},
        )
        symbols.append(symbol)
        return symbol, qual

    def _visit_function(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        *,
        scope: _Scope,
        symbols: list[SymbolInfo],
        imports: list[ImportInfo],
        text: str,
        exported_all: set[str],
    ) -> None:
        is_async = isinstance(node, ast.AsyncFunctionDef)
        args = []
        for arg in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]:
            args.append({"name": arg.arg, "annotation": _unparse(arg.annotation)})
        metadata: dict[str, object] = {
            "is_async": is_async,
            "returns": _unparse(node.returns),
            "args": args,
        }
        _, qual = self._symbol(
            node,
            name=node.name,
            symbol_type="async_function" if is_async else "function",
            scope=scope,
            symbols=symbols,
            exported_all=exported_all,
            metadata=metadata,
        )
        self._visit_body(
            node.body,
            scope=_Scope("function", qual, qual, scope.type_only),
            symbols=symbols,
            imports=imports,
            text=text,
            exported_all=exported_all,
        )

    def _visit_class(
        self,
        node: ast.ClassDef,
        *,
        scope: _Scope,
        symbols: list[SymbolInfo],
        imports: list[ImportInfo],
        text: str,
        exported_all: set[str],
    ) -> None:
        metadata: dict[str, object] = {
            "bases": [_unparse(base) for base in node.bases],
            "keywords": [{"name": kw.arg, "value": _unparse(kw.value)} for kw in node.keywords],
        }
        _, qual = self._symbol(
            node,
            name=node.name,
            symbol_type="class",
            scope=scope,
            symbols=symbols,
            exported_all=exported_all,
            metadata=metadata,
        )
        self._visit_body(
            node.body,
            scope=_Scope("class", qual, qual, scope.type_only),
            symbols=symbols,
            imports=imports,
            text=text,
            exported_all=exported_all,
        )

    def _collect_variables(
        self,
        node: ast.Assign | ast.AnnAssign | ast.AugAssign,
        *,
        scope: _Scope,
        symbols: list[SymbolInfo],
        text: str,
        exported_all: set[str],
    ) -> None:
        targets: list[ast.expr] = []
        annotation: str | None = None
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
            annotation = _unparse(node.annotation)
        else:
            targets = [node.target]
        names: list[str] = []
        for target in targets:
            if isinstance(target, ast.Name):
                names.append(target.id)
            elif isinstance(target, (ast.Tuple, ast.List)):
                names.extend(elt.id for elt in target.elts if isinstance(elt, ast.Name))
        for name in names:
            self._symbol(
                node,
                name=name,
                symbol_type="variable",
                scope=scope,
                symbols=symbols,
                exported_all=exported_all,
                metadata={"annotation": annotation},
            )

    def _collect_import(
        self,
        node: ast.Import | ast.ImportFrom,
        imports: list[ImportInfo],
        text: str,
        *,
        type_only: bool,
    ) -> None:
        line = getattr(node, "lineno", 1)
        column = getattr(node, "col_offset", 0)
        evidence = _line_text(text, line)
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".")[0]
                imports.append(
                    ImportInfo(
                        raw_specifier=alias.name,
                        imported_names=[alias.name],
                        alias=alias.asname,
                        import_kind="python_import",
                        line=line,
                        column=column,
                        evidence_text=evidence,
                        adapter="python-ast",
                        module=alias.name,
                        level=0,
                        parser_version=PARSER_VERSION,
                        is_type_only=type_only,
                        bindings=[ImportBinding(alias.name, local, "module", type_only)],
                    )
                )
            return
        level = node.level or 0
        module = node.module or ""
        spec = ("." * level) + module
        names = [alias.name for alias in node.names]
        bindings = [
            ImportBinding(alias.name, alias.asname or alias.name, "named", type_only)
            for alias in node.names
        ]
        alias_value = next((alias.asname for alias in node.names if alias.asname), None)
        imports.append(
            ImportInfo(
                raw_specifier=spec,
                imported_names=names,
                alias=alias_value,
                import_kind="python_from",
                line=line,
                column=column,
                evidence_text=evidence,
                adapter="python-ast",
                is_relative=level > 0,
                is_type_only=type_only,
                module=module or None,
                level=level,
                parser_version=PARSER_VERSION,
                bindings=bindings,
            )
        )

    def _collect_calls(self, node: ast.AST, imports: list[ImportInfo], text: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(child, ast.Call):
                name = ""
                if isinstance(child.func, ast.Name):
                    name = child.func.id
                elif (
                    isinstance(child.func, ast.Attribute)
                    and isinstance(child.func.value, ast.Name)
                    and child.func.value.id == "importlib"
                    and child.func.attr == "import_module"
                ):
                    name = "import_module"
                if name in {"__import__", "import_module"} and child.args:
                    first = child.args[0]
                    literal = first.value if isinstance(first, ast.Constant) and isinstance(first.value, str) else None
                    line = getattr(child, "lineno", 1)
                    imports.append(
                        ImportInfo(
                            raw_specifier=literal if literal is not None else "<dynamic>",
                            imported_names=["*"] if literal else [],
                            alias=None,
                            import_kind="dynamic",
                            line=line,
                            column=getattr(child, "col_offset", 0),
                            evidence_text=_line_text(text, line),
                            adapter="python-ast",
                            is_dynamic=True,
                            module=literal,
                            parser_version=PARSER_VERSION,
                            bindings=[ImportBinding(literal or "<dynamic>", "<dynamic>", "dynamic")],
                        )
                    )
            self._collect_calls(child, imports, text)
