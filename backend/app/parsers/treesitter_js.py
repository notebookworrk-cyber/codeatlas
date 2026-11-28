"""JavaScript/JSX/TypeScript/TSX adapter using Tree-sitter.

Declarations keep their lexical parent. Imports keep per-name bindings,
including aliases and type-only specifiers. Syntax errors are reported as
structured issues and never presented as a complete parse.
"""

from __future__ import annotations

from dataclasses import dataclass

from tree_sitter import Language, Node, Parser

from app.parsers.base import (
    PARSE_STATUS_PARTIAL,
    PARSE_STATUS_SUCCESS,
    ImportBinding,
    ImportInfo,
    ParseIssue,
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

PARSER_VERSION = "tree-sitter-js-2"
ADAPTER_NAME = "tree-sitter"

JS_EXTENSIONS = (".js", ".mjs", ".cjs", ".jsx")
TS_EXTENSIONS = (".ts", ".mts", ".cts")
TSX_EXTENSIONS = (".tsx",)
MAX_ISSUES = 50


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
        value = _text(name)
        if value and not value.startswith("("):
            return value
    for child in node.named_children:
        if child.type == "identifier":
            return _text(child)
    return None


def _walk(node: Node, fn) -> None:  # type: ignore[no-untyped-def]
    fn(node)
    for child in node.named_children:
        _walk(child, fn)


@dataclass
class _Scope:
    kind: str
    qual: str | None
    prefix: str
    exported: bool = False
    export_kind: str = "none"
    type_only: bool = False


def _is_exported(node: Node) -> tuple[bool, str]:
    parent = node.parent
    if parent is not None and parent.type == "export_statement":
        raw = _text(parent)
        if "export default" in raw:
            return True, "default"
        if "export type" in raw:
            return True, "type"
        return True, "named"
    return False, "none"


def _module_name(path: str) -> str:
    norm = path.replace("\\", "/").strip("/")
    for suffix in (".tsx", ".jsx", ".mjs", ".cjs", ".mts", ".cts", ".ts", ".js"):
        if norm.endswith(suffix):
            norm = norm[: -len(suffix)]
            break
    if norm.endswith(".d"):
        norm = norm[:-2]
    return ".".join(part for part in norm.split("/") if part) or "module"


class TreeSitterJsAdapter:
    adapter_name = ADAPTER_NAME
    parser_version = PARSER_VERSION
    extensions = JS_EXTENSIONS + TS_EXTENSIONS + TSX_EXTENSIONS

    def __init__(self, language: str) -> None:
        self.language = language

    def parse(self, *, path: str, text: str) -> ParseResult:
        result = ParseResult(
            path=path,
            language=self.language,
            adapter=ADAPTER_NAME,
            parser_version=PARSER_VERSION,
        )
        try:
            parser = Parser(_language_for(self.language))
            tree = parser.parse(text.encode("utf-8", errors="replace"))
            root = tree.root_node
        except Exception as exc:  # noqa: BLE001
            result.parse_status = PARSE_STATUS_PARTIAL
            result.add_issue(ParseIssue(message=f"{type(exc).__name__}: {exc}", code="parser_failure"))
            return result

        module_qual = _module_name(path)
        result.symbols.append(
            SymbolInfo(
                name=module_qual.rsplit(".", 1)[-1] or module_qual,
                qualified_name=module_qual,
                symbol_type="module",
                start_line=1,
                end_line=max(1, root.end_point[0] + 1),
                is_exported=True,
                export_kind="module",
                metadata={"module": module_qual},
            )
        )

        export_names = self._export_names(root)
        self._extract_symbols(
            root,
            scope=_Scope(kind="module", qual=None, prefix="", type_only=self.language in {"typescript", "tsx"} and False),
            text=text,
            out=result.symbols,
            export_names=export_names,
        )
        _walk(root, lambda node: self._extract_import(node, text, result.imports))

        issues: list[ParseIssue] = []
        _walk(
            root,
            lambda node: issues.append(
                ParseIssue(
                    message="Tree-sitter reported an incomplete syntax node",
                    line=node.start_point[0] + 1,
                    column=node.start_point[1],
                    code=node.type.lower(),
                )
            )
            if node.type in {"ERROR", "MISSING"} and len(issues) < MAX_ISSUES
            else None,
        )
        result.issues = issues
        result.parse_errors = [issue.message for issue in issues]
        if root.has_error or issues:
            result.parse_status = PARSE_STATUS_PARTIAL
            if not issues:
                result.add_issue(ParseIssue(message="Tree-sitter reported syntax errors; results may be partial.", code="syntax_error"))
        else:
            result.parse_status = PARSE_STATUS_SUCCESS
        return result

    def _export_names(self, root: Node) -> set[str]:
        names: set[str] = set()
        for node in self._nodes(root):
            if node.type == "export_specifier":
                name = _name_of(node)
                if name:
                    names.add(name)
        return names

    @staticmethod
    def _nodes(root: Node):  # type: ignore[no-untyped-def]
        stack = [root]
        while stack:
            node = stack.pop()
            yield node
            stack.extend(reversed(node.named_children))

    def _symbol(
        self,
        node: Node,
        *,
        name: str,
        symbol_type: str,
        scope: _Scope,
        out: list[SymbolInfo],
        metadata: dict[str, object] | None = None,
        exported: bool | None = None,
        export_kind: str | None = None,
        visibility: str | None = None,
    ) -> tuple[SymbolInfo, str]:
        qual = f"{scope.prefix}.{name}" if scope.prefix else name
        is_exported, default_kind = _is_exported(node)
        if scope.exported:
            is_exported = True
        if exported is not None:
            is_exported = exported
        kind = export_kind or (scope.export_kind if scope.exported else default_kind)
        if visibility is None and name.startswith("#"):
            visibility = "private"
        symbol = SymbolInfo(
            name=name,
            qualified_name=qual,
            symbol_type=symbol_type,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            parent_qualified_name=scope.qual,
            is_exported=is_exported,
            visibility=visibility,
            decorators=[],
            export_kind=kind,
            metadata=metadata or {},
        )
        out.append(symbol)
        return symbol, qual

    def _extract_symbols(self, node: Node, *, scope: _Scope, text: str, out: list[SymbolInfo], export_names: set[str]) -> None:
        node_type = node.type
        child_scope = scope
        handled = False

        if node_type in {"class_declaration", "abstract_class_declaration", "class"}:
            name = _name_of(node)
            if name:
                metadata: dict[str, object] = self._class_metadata(node)
                sym_type = "abstract_class" if node_type == "abstract_class_declaration" else "class"
                _, qual = self._symbol(node, name=name, symbol_type=sym_type, scope=scope, out=out, metadata=metadata)
                child_scope = _Scope("class", qual, qual, scope.exported, scope.export_kind, scope.type_only)
            handled = True
        elif node_type in {"function_declaration", "generator_function_declaration", "function_expression", "function_signature"}:
            name = _name_of(node) or ("default" if scope.export_kind == "default" else None)
            if name:
                sym_type = {
                    "generator_function_declaration": "generator_function",
                    "function_expression": "function_expression",
                    "function_signature": "function",
                }.get(node_type, "function")
                _, qual = self._symbol(
                    node,
                    name=name,
                    symbol_type=sym_type,
                    scope=scope,
                    out=out,
                    metadata=self._function_metadata(node),
                )
                child_scope = _Scope("function", qual, qual, scope.exported, scope.export_kind, scope.type_only)
            handled = True
        elif node_type == "method_definition":
            name, sym_type = self._method_name(node)
            if name:
                _, qual = self._symbol(
                    node,
                    name=name,
                    symbol_type=sym_type,
                    scope=scope,
                    out=out,
                    metadata=self._method_metadata(node),
                    visibility=self._accessibility(node),
                )
                child_scope = _Scope("function", qual, qual, False, "none", scope.type_only)
            handled = True
        elif node_type in {"method_signature", "abstract_method_signature"}:
            name = _name_of(node)
            if name:
                _, qual = self._symbol(node, name=name, symbol_type="method", scope=scope, out=out)
                child_scope = _Scope("function", qual, qual, False, "none", scope.type_only)
            handled = True
        elif node_type in {"public_field_definition", "field_definition"}:
            name = _name_of(node)
            if name:
                value = node.child_by_field_name("value")
                function_like = value is not None and value.type in {"arrow_function", "function", "function_expression"}
                sym_type = "method" if function_like else "variable"
                _, qual = self._symbol(
                    node,
                    name=name,
                    symbol_type=sym_type,
                    scope=scope,
                    out=out,
                    metadata={"field": True, "annotation": _text(node.child_by_field_name("type")) or None},
                    visibility=self._accessibility(node),
                )
                if function_like and value is not None:
                    child_scope = _Scope("function", qual, qual, False, "none", scope.type_only)
            handled = True
        elif node_type == "variable_declarator":
            name_node = node.child_by_field_name("name")
            value = node.child_by_field_name("value")
            if name_node is not None and name_node.type == "identifier":
                name = _text(name_node)
                if value is not None and value.type in {"arrow_function", "function", "function_expression"}:
                    sym_type = "arrow_function" if value.type == "arrow_function" else "function_expression"
                    _, qual = self._symbol(node, name=name, symbol_type=sym_type, scope=scope, out=out, metadata=self._function_metadata(value))
                    child_scope = _Scope("function", qual, qual, False, "none", scope.type_only)
                elif scope.kind in {"module", "namespace"}:
                    self._symbol(
                        node,
                        name=name,
                        symbol_type="variable",
                        scope=scope,
                        out=out,
                        metadata={"annotation": _text(node.child_by_field_name("type")) or None},
                    )
            handled = True
        elif node_type in {"interface_declaration", "type_alias_declaration", "enum_declaration"}:
            name = _name_of(node)
            if name:
                sym_type = {
                    "interface_declaration": "interface",
                    "type_alias_declaration": "type_alias",
                    "enum_declaration": "enum",
                }[node_type]
                self._symbol(node, name=name, symbol_type=sym_type, scope=scope, out=out, metadata=self._type_metadata(node))
            handled = True
        elif node_type in {"module", "internal_module", "namespace_declaration"}:
            name = _name_of(node) or _text(node.child_by_field_name("name"))
            if name:
                _, qual = self._symbol(node, name=name, symbol_type="namespace", scope=scope, out=out)
                child_scope = _Scope("namespace", qual, qual, scope.exported, scope.export_kind, scope.type_only)
            handled = True
        elif node_type == "export_statement":
            raw = _text(node)
            if "export default" in raw:
                child_scope = _Scope(scope.kind, scope.qual, scope.prefix, True, "default", scope.type_only)
            elif "export type" in raw:
                child_scope = _Scope(scope.kind, scope.qual, scope.prefix, True, "type", True)
            else:
                child_scope = _Scope(scope.kind, scope.qual, scope.prefix, True, "named", scope.type_only)
            handled = True

        for child in node.named_children:
            if handled and child_scope is scope and child.type in {
                "class_body", "statement_block", "interface_body", "enum_body", "object_type", "type_parameters"
            }:
                pass
            self._extract_symbols(child, scope=child_scope, text=text, out=out, export_names=export_names)

        if node_type in {"class_body", "statement_block"} and scope.kind != "module":
            return

        if export_names and node_type in {"identifier"} and _text(node) in export_names:
            pass

    @staticmethod
    def _class_metadata(node: Node) -> dict[str, object]:
        metadata: dict[str, object] = {}
        found: list[Node] = []
        heritage = next((c for c in node.named_children if c.type == "class_heritage"), None)
        if heritage is not None:
            _walk(heritage, lambda child: found.append(child) if child.type in {
                "extends_clause", "implements_clause"
            } else None)
        found.extend(c for c in node.named_children if c.type == "type_parameters")
        for child in found:
            if child.type == "extends_clause":
                metadata["extends"] = _text(child).removeprefix("extends").strip()
            elif child.type == "implements_clause":
                metadata["implements"] = _text(child).removeprefix("implements").strip()
            elif child.type == "type_parameters":
                metadata["type_parameters"] = [
                    _text(p) for p in child.named_children if p.type == "type_parameter"
                ]
        return metadata

    @staticmethod
    def _accessibility(node: Node) -> str | None:
        for child in node.named_children:
            if child.type == "accessibility_modifier":
                return _text(child)
        return None

    @staticmethod
    def _function_metadata(node: Node) -> dict[str, object]:
        text = _text(node)
        metadata: dict[str, object] = {"is_async": text.lstrip().startswith("async")}
        for child in node.named_children:
            if child.type == "type_parameters":
                metadata["type_parameters"] = [_text(p) for p in child.named_children if p.type == "type_parameter"]
            elif child.type == "type_annotation":
                metadata["returns"] = _text(child).lstrip(":").strip()
        return metadata

    @staticmethod
    def _method_metadata(node: Node) -> dict[str, object]:
        metadata: dict[str, object] = {}
        text = _text(node)
        metadata["static"] = text.lstrip().startswith("static")
        metadata["async"] = "async " in text
        for child in node.named_children:
            if child.type == "accessibility_modifier":
                metadata["visibility"] = _text(child)
            elif child.type == "type_parameters":
                metadata["type_parameters"] = [_text(p) for p in child.named_children if p.type == "type_parameter"]
        return metadata

    @staticmethod
    def _method_name(node: Node) -> tuple[str | None, str]:
        raw = _text(node).lstrip()
        name: str | None = None
        kind = "method"
        if raw.startswith("get "):
            kind = "getter"
        elif raw.startswith("set "):
            kind = "setter"
        name_node = node.child_by_field_name("name")
        if name_node is not None:
            name = _text(name_node)
        if name in {"get", "set"} or raw.startswith("constructor"):
            name = "constructor"
            kind = "constructor"
        return name, kind

    @staticmethod
    def _type_metadata(node: Node) -> dict[str, object]:
        metadata: dict[str, object] = {}
        for child in node.named_children:
            if child.type == "type_parameters":
                metadata["type_parameters"] = [_text(p) for p in child.named_children if p.type == "type_parameter"]
            elif child.type in {"type_annotation", "type"}:
                metadata["definition"] = _text(child)[:500]
            elif child.type in {"property_signature", "method_signature", "enum_assignment", "enum_body"}:
                members = metadata.setdefault("members", [])
                if isinstance(members, list):
                    name = _name_of(child) or _text(child).split(":", 1)[0].strip()
                    if name and name not in members:
                        members.append(name)
        return metadata

    def _specifier_bindings(self, node: Node) -> tuple[list[ImportBinding], bool]:
        bindings: list[ImportBinding] = []
        any_plain = False
        statement_type_only = _text(node).lstrip().startswith("import type")
        for child in node.named_children:
            if child.type != "import_clause":
                continue
            for clause in child.named_children:
                if clause.type == "identifier":
                    bindings.append(ImportBinding("default", _text(clause), "default"))
                    any_plain = True
                elif clause.type == "namespace_import":
                    name = _text(clause.child_by_field_name("name"))
                    bindings.append(ImportBinding("*", name, "namespace"))
                    any_plain = True
                elif clause.type == "named_imports":
                    for specifier in clause.named_children:
                        if specifier.type != "import_specifier":
                            continue
                        original = specifier.child_by_field_name("name") or specifier.child_by_field_name("alias")
                        alias = specifier.child_by_field_name("alias")
                        imported = _text(original)
                        local = _text(alias) if alias is not None else imported
                        type_only = statement_type_only or _text(specifier).lstrip().startswith("type ")
                        bindings.append(ImportBinding(imported, local, "named", type_only))
                        any_plain = any_plain or not type_only
        return bindings, statement_type_only or (not any_plain and bool(bindings))

    def _export_bindings(self, node: Node) -> tuple[list[ImportBinding], bool]:
        bindings: list[ImportBinding] = []
        all_type_only = True
        for child in node.named_children:
            if child.type == "export_clause":
                for specifier in child.named_children:
                    if specifier.type != "export_specifier":
                        continue
                    original = specifier.child_by_field_name("name") or specifier.child_by_field_name("alias")
                    alias = specifier.child_by_field_name("alias")
                    imported = _text(original)
                    local = _text(alias) if alias is not None else imported
                    type_only = _text(specifier).lstrip().startswith("type ")
                    bindings.append(ImportBinding(imported, local, "named", type_only))
                    all_type_only = all_type_only and type_only
            elif child.type == "namespace_export":
                bindings.append(ImportBinding("*", "*", "namespace"))
                all_type_only = False
        return bindings, all_type_only

    def _extract_import(self, node: Node, text: str, out: list[ImportInfo]) -> None:
        line = node.start_point[0] + 1
        column = node.start_point[1]
        evidence = _evidence(node, text)
        if node.type == "import_statement":
            source = _string_value(node.child_by_field_name("source"))
            if source is None:
                # TypeScript `import x = require("y")`.
                for child in node.named_children:
                    if child.type == "import_require_clause":
                        source = _string_value(child.child_by_field_name("source"))
                        name_node = child.child_by_field_name("name")
                        if source is not None:
                            out.append(
                                ImportInfo(
                                    raw_specifier=source,
                                    imported_names=["*"],
                                    alias=_text(name_node) if name_node is not None else None,
                                    import_kind="require",
                                    line=line,
                                    column=column,
                                    evidence_text=evidence,
                                    adapter=ADAPTER_NAME,
                                    parser_version=PARSER_VERSION,
                                    bindings=[ImportBinding("*", _text(name_node), "require")],
                                )
                            )
                        return
            if source is None:
                return
            bindings, all_type_only = self._specifier_bindings(node)
            raw = _text(node).lstrip()
            type_only = raw.startswith("import type") or all_type_only
            out.append(
                ImportInfo(
                    raw_specifier=source,
                    imported_names=[binding.imported for binding in bindings] or ["*"],
                    alias=next((b.local for b in bindings if b.kind in {"default", "namespace"}), None),
                    import_kind="type_only" if type_only else "static",
                    line=line,
                    column=column,
                    evidence_text=evidence,
                    adapter=ADAPTER_NAME,
                    is_relative=source.startswith("."),
                    is_type_only=type_only,
                    parser_version=PARSER_VERSION,
                    bindings=bindings or [ImportBinding("*", "*", "side_effect")],
                )
            )
            return
        if node.type == "export_statement":
            source = _string_value(node.child_by_field_name("source"))
            if source is None:
                return
            bindings, all_type_only = self._export_bindings(node)
            out.append(
                ImportInfo(
                    raw_specifier=source,
                    imported_names=[binding.imported for binding in bindings] or ["*"],
                    alias=None,
                    import_kind="reexport",
                    line=line,
                    column=column,
                    evidence_text=evidence,
                    adapter=ADAPTER_NAME,
                    is_relative=source.startswith("."),
                    is_type_only=all_type_only and bool(bindings),
                    parser_version=PARSER_VERSION,
                    bindings=bindings or [ImportBinding("*", "*", "namespace")],
                )
            )
            return
        if node.type == "call_expression":
            fn = node.child_by_field_name("function")
            fn_name = _text(fn)
            args = node.child_by_field_name("arguments")
            first = args.named_children[0] if args is not None and args.named_children else None
            arg_value = _string_value(first)
            if fn_name == "require" and arg_value is not None:
                bindings = self._require_bindings(node, arg_value)
                out.append(
                    ImportInfo(
                        raw_specifier=arg_value,
                        imported_names=[b.imported for b in bindings],
                        alias=None,
                        import_kind="require",
                        line=line,
                        column=column,
                        evidence_text=evidence,
                        adapter=ADAPTER_NAME,
                        is_relative=arg_value.startswith("."),
                        parser_version=PARSER_VERSION,
                        bindings=bindings,
                    )
                )
            elif fn_name in {"import", "dynamic_import"}:
                if arg_value is not None:
                    bindings = [ImportBinding("*", "*", "namespace")]
                else:
                    arg_value = "<dynamic>"
                    bindings = []
                out.append(
                    ImportInfo(
                        raw_specifier=arg_value,
                        imported_names=["*"] if bindings else [],
                        alias=None,
                        import_kind="dynamic",
                        line=line,
                        column=column,
                        evidence_text=evidence,
                        adapter=ADAPTER_NAME,
                        is_relative=arg_value.startswith("."),
                        is_dynamic=True,
                        parser_version=PARSER_VERSION,
                        bindings=bindings,
                    )
                )

    @staticmethod
    def _require_bindings(node: Node, specifier: str) -> list[ImportBinding]:
        parent = node.parent
        if parent is not None and parent.type == "variable_declarator":
            name_node = parent.child_by_field_name("name")
            if name_node is not None and name_node.type == "identifier":
                return [ImportBinding("default", _text(name_node), "require")]
            if name_node is not None and name_node.type == "object_pattern":
                bindings: list[ImportBinding] = []
                for child in name_node.named_children:
                    if child.type == "shorthand_property_identifier_pattern":
                        bindings.append(ImportBinding(_text(child), _text(child), "named"))
                    elif child.type == "object_assignment_pattern":
                        left = child.child_by_field_name("left")
                        right = child.child_by_field_name("right")
                        if left is not None and right is not None:
                            bindings.append(ImportBinding(_text(left), _text(right), "named"))
                return bindings
        return [ImportBinding("*", "*", "side_effect")]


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
