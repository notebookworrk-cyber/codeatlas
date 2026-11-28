"""M2 analysis engine: symbols, imports, resolution, evidence, cycles."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from app.database.engine import session_scope
from app.models.dependency import Dependency
from app.models.import_ import ImportModel


def _wait_done(client, repo_id: str, timeout: float = 15.0) -> dict:  # type: ignore[no-untyped-def]
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        last = client.get(f"/api/repositories/{repo_id}/scan-status").json()
        if last["status"] in ("completed", "cancelled", "failed", "interrupted"):
            return last
        time.sleep(0.05)
    return last


def _scan(client, tmp_path: Path, fixture: str) -> tuple[str, Path]:  # type: ignore[no-untyped-def]
    src = Path(__file__).resolve().parent.parent.parent / "fixtures" / fixture
    dest = tmp_path / fixture
    shutil.copytree(src, dest)
    repo = client.post("/api/repositories", json={"path": str(dest), "start_scan": False}).json()
    r = client.post(f"/api/repositories/{repo['id']}/scan", json={"mode": "full"})
    assert r.status_code == 202
    status = _wait_done(client, repo["id"])
    assert status["status"] == "completed", status
    return repo["id"], dest


def _edges(client, repo_id: str) -> set[tuple[str, str]]:  # type: ignore[no-untyped-def]
    deps = client.get(f"/api/repositories/{repo_id}/dependencies").json()
    return {(d["source_path"], d["target_path"]) for d in deps}


def _imports(client, repo_id: str) -> list[dict]:  # type: ignore[no-untyped-def]
    return client.get(f"/api/repositories/{repo_id}/imports").json()


def test_python_relative_and_src_layout(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id, _ = _scan(client, tmp_path, "02-python-relative")
    edges = _edges(client, repo_id)
    assert ("main.py", "pkg/a.py") in edges
    assert ("pkg/a.py", "pkg/b.py") in edges
    assert ("pkg/a.py", "pkg/c.py") in edges
    assert ("src/mypkg/service.py", "src/mypkg/__init__.py") in edges

    symbols = client.get(f"/api/repositories/{repo_id}/symbols").json()
    names = {s["name"] for s in symbols}
    assert "a" in names and "b" in names and "c" in names
    assert any(s["name"] == "run" for s in symbols)
    assert any(s["symbol_type"] == "module" for s in symbols)

    summary = client.get(f"/api/repositories/{repo_id}/analysis-summary").json()
    assert summary["parsed"] >= 5
    assert summary["failed"] == 0
    assert summary["edges"] >= 4
    assert summary["unresolved"] == 0


def test_javascript_requires_dynamic_and_external(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id, _ = _scan(client, tmp_path, "03-javascript")
    edges = _edges(client, repo_id)
    assert ("a.js", "b.js") in edges
    assert ("index.js", "a.js") in edges
    assert ("index.js", "b.js") in edges

    imports = _imports(client, repo_id)
    ext = client.get(f"/api/repositories/{repo_id}/external-dependencies").json()
    assert any(e["package_name"] == "react" for e in ext)
    assert any(i["import_kind"] == "require" and i["resolution_status"] == "resolved_local" for i in imports)
    assert any(i["import_kind"] == "dynamic" and i["resolution_status"] == "resolved_local" for i in imports)

    symbols = client.get(f"/api/repositories/{repo_id}/symbols").json()
    assert any(s["name"] == "a" and s["symbol_type"] == "arrow_function" for s in symbols)


def test_typescript_path_alias(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id, _ = _scan(client, tmp_path, "04-typescript")
    edges = _edges(client, repo_id)
    assert ("src/main.ts", "src/helper.ts") in edges
    assert ("src/main.ts", "src/local.ts") in edges
    aliased = [i for i in _imports(client, repo_id) if i["raw_specifier"] == "@lib/helper"]
    assert aliased and aliased[0]["resolution_status"] == "resolved_local"


def test_tsx_and_namespace_alias(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id, _ = _scan(client, tmp_path, "05-react-tsx")
    edges = _edges(client, repo_id)
    assert ("App.tsx", "components/Button.tsx") in edges
    assert ("index.tsx", "App.tsx") in edges
    ext = client.get(f"/api/repositories/{repo_id}/external-dependencies").json()
    assert any(e["package_name"] == "react" for e in ext)


def test_cycle_detection(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id, _ = _scan(client, tmp_path, "07-circular")
    edges = _edges(client, repo_id)
    assert ("a.py", "b.py") in edges
    assert ("b.py", "a.py") in edges
    cycles = client.get(f"/api/repositories/{repo_id}/cycles").json()
    assert any({"a.py", "b.py"} <= set(c["members"]) for c in cycles)


def test_unresolved_and_builtin_classification(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id, _ = _scan(client, tmp_path, "08-unresolved")
    imports = _imports(client, repo_id)
    statuses = {i["raw_specifier"]: i["resolution_status"] for i in imports}
    assert statuses["./missing"] == "unresolved"
    assert statuses["some-pkg"] == "unresolved"  # undeclared bare import stays unresolved
    ext = client.get(f"/api/repositories/{repo_id}/external-dependencies").json()
    assert any(e["package_name"] == "fs" and e["is_builtin"] for e in ext)
    assert _edges(client, repo_id) == set()  # unresolved/external never become graph edges


def test_malformed_python_reported_not_invented(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id, _ = _scan(client, tmp_path, "13-malformed")
    files = client.get(f"/api/repositories/{repo_id}/files").json()["items"]
    statuses = {f["relative_path"]: f["parse_status"] for f in files}
    assert statuses["bad.py"] == "failed"
    assert statuses["ok.py"] == "success"
    imports = _imports(client, repo_id)
    assert all(i["source_path"] != "bad.py" for i in imports)


def test_evidence_and_unsupported_separation(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id, _ = _scan(client, tmp_path, "06-mixed")
    edges = client.get(f"/api/repositories/{repo_id}/dependencies").json()
    assert edges
    e = edges[0]
    assert e["evidence_text"] and e["line"] >= 1
    assert e["adapter"] in {"python-ast", "tree-sitter"}
    assert e["confidence"] == "confirmed"

    with session_scope() as session:
        local_edges = session.query(Dependency).filter(Dependency.repository_id == repo_id).count()
        unresolved = session.query(ImportModel).filter(
            ImportModel.repository_id == repo_id, ImportModel.resolution_status == "unresolved"
        ).count()
        assert local_edges == len(edges)
        assert unresolved >= 0


def test_exclusions_during_analysis(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    repo_id, _ = _scan(client, tmp_path, "11-excluded")
    files = client.get(f"/api/repositories/{repo_id}/files").json()["items"]
    paths = {f["relative_path"] for f in files}
    assert "main.py" in paths
    assert "ignored.py" not in paths
    assert not any(p.startswith("node_modules/") for p in paths)
