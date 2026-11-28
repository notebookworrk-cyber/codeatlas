"""Performance benchmark for CODEATLAS against synthetic repositories.

Usage: start the backend, then:
    python scripts/benchmark.py --sizes 1000 5000 20000

Creates temporary repositories outside the project. Never analyzes user data.
"""

from __future__ import annotations

import argparse
import json
import tempfile
import time
from pathlib import Path

import httpx


def generate_repo(root: Path, file_count: int) -> None:
    root.mkdir(parents=True, exist_ok=True)
    packages = max(1, file_count // 100)
    for p in range(packages):
        (root / f"pkg{p:04d}").mkdir(exist_ok=True)
        (root / f"pkg{p:04d}" / "__init__.py").write_text("", encoding="utf-8")

    created = 0
    i = 0
    while created < file_count:
        package = i % packages
        local = i // packages
        path = root / f"pkg{package:04d}" / f"module{local:06d}.py"
        target = f"pkg{(package + 1) % packages:04d}.module{local:06d}"
        path.write_text(
            "from typing import List\n\n"
            f"def helper_{local}(values: List[int]) -> int:\n"
            "    total = 0\n"
            "    for value in values:\n"
            "        if value > 0:\n"
            "            total += value\n"
            "    return total\n\n"
            f"VALUE = {local}\n",
            encoding="utf-8",
        )
        created += 1
        i += 1


def wait_scan(client: httpx.Client, repo_id: str, timeout: float = 600.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"/api/repositories/{repo_id}/scan-status")
        response.raise_for_status()
        body = response.json()
        if body["status"] in ("completed", "cancelled", "failed", "interrupted"):
            return body
        time.sleep(0.2)
    raise TimeoutError("scan did not finish")


def timed(client: httpx.Client, method: str, path: str, **kwargs) -> tuple[float, httpx.Response]:
    start = time.perf_counter()
    response = client.request(method, path, **kwargs)
    return round((time.perf_counter() - start) * 1000, 1), response


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", nargs="+", type=int, default=[1000, 5000, 20000])
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    results = []
    with httpx.Client(base_url=args.base_url, timeout=120.0) as client:
        health = client.get("/api/health")
        health.raise_for_status()
        for size in args.sizes:
            root = Path(tempfile.mkdtemp(prefix=f"codeatlas-bench-{size}-"))
            generate_repo(root, size)
            repo = client.post("/api/repositories", json={"path": str(root), "start_scan": False}).json()
            repo_id = repo["id"]

            timed(client, "POST", f"/api/repositories/{repo_id}/scan", json={"mode": "full"})
            status = wait_scan(client, repo_id)
            total_ms = int(status.get("stats", {}).get("duration_ms", 0))

            arch_ms, arch = timed(client, "GET", f"/api/repositories/{repo_id}/architecture", params={"granularity": "file", "limit": 300})
            health_ms, _ = timed(client, "GET", f"/api/repositories/{repo_id}/code-health")
            search_ms, _ = timed(client, "GET", f"/api/repositories/{repo_id}/search", params={"q": "helper", "limit": 100})
            stats = status.get("stats", {})
            entry = {
                "files": size,
                "scan_and_analyze_ms": total_ms,
                "architecture_api_ms": arch_ms,
                "health_api_ms": health_ms,
                "search_api_ms": search_ms,
                "parsed": stats.get("parsed", 0),
                "failed": stats.get("failed", 0),
                "edges": stats.get("edges", 0),
                "unresolved": stats.get("unresolved", 0),
                "graph_nodes_returned": arch.json().get("meta", {}).get("returned_nodes", 0) if arch.status_code == 200 else 0,
            }
            results.append(entry)
            print(json.dumps(entry))

    print(json.dumps({"results": results}, indent=2))


if __name__ == "__main__":
    main()
