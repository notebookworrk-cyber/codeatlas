"""Smoke tests for system endpoints and local API protection."""

from __future__ import annotations


def test_health_ok(client) -> None:  # type: ignore[no-untyped-def]
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["version"]


def test_system_info_local_only(client) -> None:  # type: ignore[no-untyped-def]
    response = client.get("/api/system/info")
    assert response.status_code == 200
    body = response.json()
    assert body["source_local_only"] is True
    assert body["app_name"] == "CODEATLAS"
    assert body["data_dir"]
    assert body["docs_url"] == "/docs"


def test_security_headers_present(client) -> None:  # type: ignore[no-untyped-def]
    response = client.get("/api/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_invalid_host_rejected(client) -> None:  # type: ignore[no-untyped-def]
    response = client.get("/api/health", headers={"host": "evil.example"})
    assert response.status_code == 400


def test_cross_origin_mutation_rejected(client) -> None:  # type: ignore[no-untyped-def]
    response = client.post("/api/__nope__", headers={"origin": "http://evil.example"})
    assert response.status_code == 403


def test_null_origin_rejected(client) -> None:  # type: ignore[no-untyped-def]
    response = client.post("/api/__nope__", headers={"origin": "null"})
    assert response.status_code == 403


def test_not_found_envelope(client) -> None:  # type: ignore[no-untyped-def]
    response = client.get("/api/__nope__")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert "message" in body["error"]
