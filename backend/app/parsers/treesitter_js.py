"""JavaScript/JSX/TypeScript/TSX adapter using tree-sitter."""

from __future__ import annotations

from tree_sitter import Language, Node, Parser

from app.parsers.base import (
    PARSE_STATUS_OK,
    PARSE_STATUS_PARTIAL,
    ImportInfo,
    ParseResult,
    SymbolInfo,
)

try:
    import tree_sitter_javascript
except ImportError:  # pragma: no cover
    tree_sitter_javascript = None  # type: ignore[assignment]

try:
    import tree_sitter_typescript
except ImportError:  # pragma: no cover
    tree_sitter_typescript = None  # type: ignore[assignment]

ADAPTER_NAME = "tree-sitter"

JS_EXTENSIONS = (".js", ".mjs", ".cjs", ".jsx")
TS_EXTENSIONS = (".ts", ".mts", ".cts")
TSX_EXTENSIONS = (".tsx",)


def _load_language(which: str) -> Language:
    if which in ("js", "jsx"):
        return Language(tree_sitter_javascript.language())
    if which == "ts":
        return Language(tree_sitter_typescript.language_typescript())
    return Language(tree_sitter_typescript.language_tsx())


_LANGUAGES: dict[str, Language] = {}


def _language_for(language: str) -> Language:
    if language not in _LANGUAGES:
        which = "jsx" if language == "jsx" else ("tsx" if language == "tsx" else ("ts" if language == "typescript" else "js"))
        _LANGUAGES[language] = _load_language(which)
    return _LANGUAGES[language]


def _text(node: Node | None) -> str:
    if node is None or node.text is None:
        return ""
    return node.text.decode("utf-8", errors="replace")


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] in {'"', "'", "`"} and value[-1] == value[0]:
        return value[1:-1]
    return value


def _string_value(node: Node | None) -> str | None:
    if node is None:
        return None
    raw = _text(node)
    if node.type in ("string", "string_fragment"):
        return _strip_quotes(raw)
    # template literal without substitutions
    if node.type == "template_string" and "${" not in raw:
        return _strip_quotes(raw)
    return None


def _evidence(node: Node, text: str) -> str:
    line = node.start_point[0]
    lines = text.splitlines()
    if 0 <= line < len(lines):
        return lines[line].strip()
    return ""


def _name_of(node: Node) -> str | None:
    name = node.child_by_field_name("name")
    if name is not None:
        return _text(name)
    for child in node.named_children:
        if child.type == "identifier":
            return _text(child)
    return None


def _walk(node: Node, fn) -> None:  # type: ignore[no-untyped-def]
    fn(node)
    for child in node.children:
        _walk(child, fn)


class TreeSitterJsAdapter:
    adapter_name = ADAPTER_NAME
    extensions = JS_EXTENSIONS + TS_EXTENSIONS + TSX_EXTENSIONS

    def __init__(self, language: str) -> None:
        self.language = language

    def parse(self, *, path: str, text: str) -> ParseResult:
        result = ParseResult(language=self.language, adapter=ADAPTER_NAME)
        parser = Parser(_language_for(self.language))
        source_bytes = text.encode("utf-8", errors="replace")
        tree = parser.parse(source_bytes)
        root = tree.root_node

        symbols: list[SymbolInfo] = []
        imports: list[ImportInfo] = []

        # module symbol
        symbols.append(
            SymbolInfo(
                name=_module_name(path),
                qualified_name=_module_name(path),
                symbol_type="module",
                start_line=1,
                end_line=max(1, root.end_point[0] + 1),
                is_exported=True,
            )
        )

        self._extract_symbols(root, text, symbols)
        _walk(root, lambda n: self._extract_imports(n, text, imports))

        result.symbols = symbols
        result.imports = imports
        result.parse_status = PARSE_STATUS_PARTIAL if root.has_error else PARSE_STATUS_OK
        if root.has_error:
            result.parse_errors = ["tree-sitter reported syntax errors; results may be partial."]
        return result

    def _extract_symbols(self, node: Node, text: str, out: list[SymbolInfo]) -> None:
        for child in node.named_children:
            self._extract_symbols(child, text, out)

        if node.type == "class_declaration":
            name = _name_of(node)
            if name:
                out.append(_sym(name, "class", node, is_exported=_is_exported(node)))
        elif node.type == "function_declaration":
            name = _name_of(node)
            if name:
                out.append(_sym(name, "function", node, is_exported=_is_exported(node)))
        elif node.type == "method_definition":
            name = _name_of(node)
            if name:
                out.append(_sym(name, "method", node))
        elif node.type == "interface_declaration":
            name = _name_of(node)
            if name:
                out.append(_sym(name, "interface", node, is_exported=_is_exported(node)))
        elif node.type == "type_alias_declaration":
            name = _name_of(node)
            if name:
                out.append(_sym(name, "type_alias", node, is_exported=_is_exported(node)))
        elif node.type == "enum_declaration":
            name = _name_of(node)
            if name:
                out.append(_sym(name, "enum", node, is_exported=_is_exported(node)))
        elif node.type in ("variable_declarator",):
            value = node.child_by_field_name("value")
            name = _name_of(node)
            if name and value is not None and value.type in ("arrow_function", "function"):
                out.append(_sym(name, "arrow_function", node, is_exported=_is_exported_parent(node)))

    def _extract_imports(self, node: Node, text: str, out: list[ImportInfo]) -> None:
        if node.type == "import_statement":
            source = _string_value(node.child_by_field_name("source"))
            if source is None:
                return
            is_type_only = _text(node).lstrip().startswith("import type") or _text(node).lstrip().startswith("import { type")
            names, alias, namespace = _imported_names(node)
            out.append(
                ImportInfo(
                    raw_specifier=source,
                    imported_names=names,
                    alias=alias or namespace,
                    import_kind="type_only" if is_type_only else "static",
                    line=node.start_point[0] + 1,
                    column=node.start_point[1],
                    evidence_text=_evidence(node, text),
                    adapter=ADAPTER_NAME,
                    is_relative=source.startswith(".") or source.startswith("/"),
                    is_dynamic=False,
                    is_type_only=is_type_only,
                )
            )
        elif node.type == "export_statement":
            source = _string_value(node.child_by_field_name("source"))
            if source:
                names, alias, namespace = _imported_names(node)
                out.append(
                    ImportInfo(
                        raw_specifier=source,
                        imported_names=names or ["*"],
                        alias=alias or namespace,
                        import_kind="reexport",
                        line=node.start_point[0] + 1,
                        column=node.start_point[1],
                        evidence_text=_evidence(node, text),
                        adapter=ADAPTER_NAME,
                        is_relative=source.startswith(".") or source.startswith("/"),
                    )
                )
        elif node.type == "call_expression":
            fn = node.child_by_field_name("function")
            fn_name = _text(fn)
            args = node.child_by_field_name("arguments")
            first = args.named_children[0] if args and args.named_children else None
            arg_value = _string_value(first)
            if fn_name == "require" and arg_value is not None:
                out.append(
                    ImportInfo(
                        raw_specifier=arg_value,
                        imported_names=[],
                        alias=None,
                        import_kind="require",
                        line=node.start_point[0] + 1,
                        column=node.start_point[1],
                        evidence_text=_evidence(node, text),
                        adapter=ADAPTER_NAME,
                        is_relative=arg_value.startswith("."),
                    )
                )
            elif fn_name == "import" or node.type == "dynamic_import":
                if arg_value is not None:
                    out.append(
                        ImportInfo(
                            raw_specifier=arg_value,
                            imported_names=["*"],
                            alias=None,
                            import_kind="dynamic",
                            line=node.start_point[0] + 1,
                            column=node.start_point[1],
                            evidence_text=_evidence(node, text),
                            adapter=ADAPTER_NAME,
                            is_relative=arg_value.startswith("."),
                            is_dynamic=True,
                        )
                    )
                else:
                    out.append(
                        ImportInfo(
                            raw_specifier="<dynamic>",
                            imported_names=[],
                            alias=None,
                            import_kind="dynamic",
                            line=node.start_point[0] + 1,
                            column=node.start_point[1],
                            evidence_text=_evidence(node, text),
                            adapter=ADAPTER_NAME,
                            is_relative=False,
                            is_dynamic=True,
                        )
                    )


def _sym(name: str, sym_type: str, node: Node, *, is_exported: bool = False) -> SymbolInfo:
    return SymbolInfo(
        name=name,
        qualified_name=name,
        symbol_type=sym_type,
        start_line=node.start_point[0] + 1,
        end_line=node.end_point[0] + 1,
        is_exported=is_exported,
    )


def _is_exported(node: Node) -> bool:
    parent = node.parent
    if parent is None:
        return False
    if parent.type == "export_statement":
        return True
    return parent.type == "export_statement"


def _is_exported_parent(node: Node) -> bool:
    current = node.parent
    while current is not None:
        if current.type == "export_statement":
            return True
        if current.type in ("program", "module"):
            return False
        current = current.parent
    return False


def _imported_names(node: Node) -> tuple[list[str], str | None, str | None]:
    names: list[str] = []
    alias: str | None = None
    namespace: str | None = None
    for child in node.named_children:
        if child.type == "import_clause":
            for sub in child.named_children:
                if sub.type == "identifier":
                    names.append(_text(sub))  # default import
                elif sub.type == "namespace_import":
                    ns = sub.child_by_field_name("name")
                    namespace = _text(ns) if ns else None
                    names.append("*")
                elif sub.type == "named_imports":
                    for imp in sub.named_children:
                        if imp.type == "import_specifier":
                            orig = imp.child_by_field_name("name") or imp.child_by_field_name("alias")
                            names.append(_text(orig) if orig else _text(imp))
                            alias_node = imp.child_by_field_name("alias")
                            if alias_node is not None:
                                alias = _text(alias_node)
        elif child.type == "export_clause":
            for imp in child.named_children:
                if imp.type == "export_specifier":
                    orig = imp.child_by_field_name("name") or imp.child_by_field_name("alias")
                    names.append(_text(orig) if orig else _text(imp))
        elif child.type == "namespace_export":
            names.append("*")
    return names, alias, namespace


def _module_name(path: str) -> str:
    norm = path.replace("\\", "/")
    base = norm.rsplit("/", 1)[-1]
    if "." in base:
        base = base.rsplit(".", 1)[0]
    return base


class JavaScriptAdapter(TreeSitterJsAdapter):
    def __init__(self) -> None:
        super().__init__("javascript")


class JSXAdapter(TreeSitterJsAdapter):
    def __init__(self) -> None:
        super().__init__("jsx")


class TypeScriptAdapter(TreeSitterJsAdapter):
    def __init__(self) -> None:
        super().__init__("typescript")


class TSXAdapter(TreeSitterJsAdapter):
    def __init__(self) -> None:
        super().__init__("tsx")
