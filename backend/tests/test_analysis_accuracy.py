"""Ground-truth tests for the intelligence engine (Prompt 02 accuracy pass)."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from app.database.engine import get_engine, get_session_factory
from app.parsers.python_ast import PythonAstAdapter
from app.parsers.registry import parse_source
from app.resolver.base import FileInfo
from app.resolver.js_ts_resolver import resolve_js_ts
from app.resolver.tsconfig import TsConfig
from app.scanner.classifier import classify_extension, is_code_language
from sqlalchemy import create_engine, text

FIXTURES = Path(__file__).resolve().parent.parent.parent / "fixtures"


def _wait_done(client, repo_id: str, timeout: float = 15.0) -> dict:  # type: ignore[no-untyped-def]
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        last = client.get(f"/api/repositories/{repo_id}/scan-status").json()
        if last["status"] in ("completed", "completed_with_errors", "cancelled", "failed", "interrupted"):
            return last
        time.sleep(0.05)
    return last


def _scan(client, tmp_path: Path, fixture: str) -> tuple[str, Path]:  # type: ignore[no-untyped-def]
    src = FIXTURES / fixture
    dest = tmp_path / fixture
    shutil.copytree(src, dest)
    repo = client.post("/api/repositories", json={"path": str(dest), "start_scan": False}).json()
    response = client.post(f"/api/repositories/{repo_id(repo)}/scan", json={"mode": "full"})
    assert response.status_code == 202
    status = _wait_done(client, repo_id(repo))
    assert status["status"] in ("completed", "completed_with_errors"), status
    return repo_id(repo), dest


def repo_id(repo: dict) -> str:
    return str(repo["id"])


def _edges(client, repo_id: str) -> set[tuple[str, str]]:  # type: ignore[no-untyped-def]
    return {
        (d["source_path"], d["target_path"])
        for d in client.get(f"/api/repositories/{repo_id}/dependencies?limit=10000").json()
    }


def _imports(client, repo_id: str) -> list[dict]:  # type: ignore[no-untyped-def]
    return client.get(f"/api/repositories/{repo_id}/imports?limit=5000").json()


def test_python_intelligence_ground_truth(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    rid, _ = _scan(client, tmp_path, "20-python-intelligence")
    edges = _edges(client, rid)
    assert ("main.py", "pkg/sub.py") in edges  # from pkg import sub -> submodule
    assert ("main.py", "pkg/__init__.py") not in edges  # no duplicate package-init edge
    assert ("main.py", "pkg/base.py") in edges
    assert ("main.py", "pkg/dynamic.py") in edges  # importlib.import_module literal
    assert ("pkg/sub.py", "pkg/base.py") in edges  # relative import

    imports = _imports(client, rid)
    by_spec = {i["raw_specifier"]: i for i in imports}
    assert by_spec["numpy"]["resolution_status"] == "external_declared"
    assert by_spec["numpy"]["declared_in"] == "requirements.txt"
    assert by_spec["os"]["resolution_status"] == "standard_library"
    assert by_spec["pkg.dynamic"]["is_dynamic"] is True
    assert by_spec["pkg.dynamic"]["resolution_status"] == "resolved_local"
    assert by_spec["pkg"]["bindings"][0]["local"] == "sub"

    symbols = client.get(f"/api/repositories/{rid}/symbols").json()
    by_qual = {s["qualified_name"]: s for s in symbols}
    service = by_qual["Service"]
    assert service["symbol_type"] == "class"
    assert service["metadata"]["bases"] == ["Base"]
    run = by_qual["Service.run"]
    assert run["parent_symbol_id"] == service["id"]
    assert run["metadata"]["returns"] == "str"
    inner = by_qual["Service.run.inner"]
    assert inner["parent_symbol_id"] == run["id"]
    nested_class = by_qual["outer.Nested"]
    assert nested_class["parent_symbol_id"] == by_qual["outer"]["id"]
    value = by_qual["Service.value"]
    assert value["symbol_type"] == "variable"
    assert value["metadata"]["annotation"] == "int"

    summary = client.get(f"/api/repositories/{rid}/analysis-summary").json()
    assert summary["parsed"] >= 5
    assert summary["failed"] == 0
    assert summary["external_declared"] >= 1
    assert summary["standard_library"] >= 1
    assert summary["unresolved"] == 0
    assert summary["edges"] == len(edges)


def test_js_ts_intelligence_ground_truth(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    rid, _ = _scan(client, tmp_path, "21-js-intelligence")
    edges = _edges(client, rid)
    assert ("src/app.ts", "src/types.ts") in edges
    assert ("src/app.ts", "src/helper.ts") in edges
    assert ("src/app.ts", "packages/ui/index.js") in edges  # workspace package entry

    import_list = _imports(client, rid)
    imports = {i["raw_specifier"]: i for i in import_list}
    assert imports["react"]["resolution_status"] == "external_declared"
    assert imports["react"]["declared_in"] == "package.json"
    assert imports["not-declared"]["resolution_status"] == "unresolved"
    type_imports = [i for i in import_list if i["raw_specifier"] == "./types" and i["is_type_only"]]
    assert type_imports, "expected a type-only import record"
    type_bindings = {b["imported"]: b for b in type_imports[0]["bindings"]}
    assert type_bindings["Foo"]["type_only"] is True
    assert imports["@lib/helper"]["resolution_method"] == "tsconfig_paths"

    symbols = client.get(f"/api/repositories/{rid}/symbols").json()
    by_qual = {s["qualified_name"]: s for s in symbols}
    widget = by_qual["Widget"]
    assert widget["export_kind"] == "named"
    assert widget["metadata"]["extends"] == "React.Component"
    render = by_qual["Widget.render"]
    assert render["parent_symbol_id"] == widget["id"]
    assert render["symbol_type"] == "method"
    assert by_qual["Widget.secret"]["visibility"] == "private"
    assert by_qual["Widget.secret"]["metadata"]["field"] is True
    assert by_qual["Widget.constructor"]["symbol_type"] == "constructor"
    assert by_qual["Color"]["symbol_type"] == "enum"
    assert by_qual["Pair"]["symbol_type"] == "type_alias"
    assert by_qual["Foo"]["symbol_type"] == "interface"
    assert by_qual["make"]["symbol_type"] == "arrow_function"


def test_advanced_cycles_ground_truth(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    rid, _ = _scan(client, tmp_path, "22-cycles-advanced")
    groups = client.get(f"/api/repositories/{rid}/cycles").json()
    sets = {frozenset(group["members"]) for group in groups}
    assert frozenset({"a.py", "b.py", "c.py"}) in sets
    assert frozenset({"x.py", "y.py"}) in sets
    assert frozenset({"self.py"}) in sets
    assert all(group["detection_status"] == "structural" for group in groups)
    assert all(group["edge_count"] >= len(group["members"]) for group in groups)


def test_python_parser_nested_hierarchy_and_dynamic() -> None:
    source = """
import importlib
from pkg import thing as alias

class Outer:
    async def method(self):
        def nested():
            return 1
        return nested
"""
    result = PythonAstAdapter().parse(path="pkg/mod.py", text=source)
    assert result.parse_status == "success"
    by_qual = {s.qualified_name: s for s in result.symbols}
    assert by_qual["Outer.method"].parent_qualified_name == "Outer"
    assert by_qual["Outer.method.nested"].parent_qualified_name == "Outer.method"
    assert by_qual["Outer.method"].metadata["is_async"] is True
    assert by_qual["pkg.mod"].name == "mod"
    assert result.imports[0].raw_specifier == "importlib"
    assert any(i.raw_specifier == "pkg" and i.bindings[0].local == "alias" for i in result.imports)


def test_parser_never_returns_false_success_on_syntax_error() -> None:
    result = parse_source(language="python", path="bad.py", text="def broken(:\n  pass\n")
    assert result.parse_status == "failed"
    assert result.parse_errors
    assert result.issues[0].line == 1
    assert result.symbols == []


def test_js_resolver_rejects_escape_and_absolute() -> None:
    files = {"secret.py": FileInfo("secret.py", "python")}
    tsconfig = TsConfig()
    escaped = resolve_js_ts(source_path="src/a.ts", specifier="../../secret", files=files, tsconfig=tsconfig)
    assert escaped.status == "unresolved"
    assert "escapes" in (escaped.reason or "")
    absolute = resolve_js_ts(source_path="src/a.ts", specifier="/etc/passwd", files=files, tsconfig=tsconfig)
    assert absolute.status == "unresolved"


def test_language_classification_distinguishes_unsupported_source() -> None:
    language, _extension, is_source = classify_extension("Main.java")
    assert language == "java"
    assert is_source is False
    assert is_code_language(language)
    assert not is_code_language("markdown")


def test_migration_0004_to_head_preserves_rows(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.config import get_settings

    monkeypatch.setenv("CODEATLAS_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()
    backend = Path(__file__).resolve().parent.parent
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "alembic"))

    command.upgrade(cfg, "0004_health_metrics")
    engine = create_engine(get_settings().resolved_database_url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO repositories (id,name,root_path,created_at,index_state,settings_json) "
                "VALUES ('r1','legacy','D:/legacy','2026-01-01','indexed','{}')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO files (id,repository_id,relative_path,filename,extension,language,size,"
                "parse_status,is_binary,is_source,created_at,updated_at) "
                "VALUES ('f1','r1','a.py','a.py','.py','python',10,'ok',0,1,'2026-01-01','2026-01-01')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO symbols (id,file_id,name,qualified_name,symbol_type,start_line,end_line,"
                "decorators_json) VALUES ('s1','f1','a','a','function',1,2,'[]')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO imports (id,repository_id,source_file_id,raw_specifier,imported_names_json,"
                "import_kind,line,column,evidence_text,adapter,resolution_status,candidates_json,confidence) "
                "VALUES ('i1','r1','f1','os','[]','python_import',1,0,'import os','python-ast','builtin','[]','confirmed')"
            )
        )

    command.upgrade(cfg, "head")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM repositories")).scalar() == 1
        assert connection.execute(text("SELECT parse_status, analysis_state FROM files WHERE id='f1'")).one() == ("success", "stale")
        assert connection.execute(text("SELECT repository_id, language, export_kind FROM symbols WHERE id='s1'")).one() == ("r1", "python", "none")
        status = connection.execute(text("SELECT resolution_status FROM imports WHERE id='i1'")).scalar()
        assert status == "standard_library"
        assert connection.execute(text("SELECT COUNT(*) FROM analysis_errors")).scalar() == 0
