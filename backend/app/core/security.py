"""Local API protection.

- Loopback binding is enforced by the server, not just CORS.
- Request origins on state-changing methods are validated.
- Host header is validated.
- Security headers are added.
"""

from __future__ import annotations

from urllib.parse import urlparse

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.types import ASGIApp

_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _host_without_port(host_header: str) -> str:
    host = host_header.strip().lower()
    if host.startswith("["):  # IPv6 literal
        return host.split("]", 1)[0].lstrip("[")
    return host.split(":", 1)[0]


class HostCheckMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, allowed_hosts: list[str]) -> None:
        super().__init__(app)
        self.allowed_hosts = {h.lower() for h in allowed_hosts}

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        host = _host_without_port(request.headers.get("host", ""))
        if host not in self.allowed_hosts:
            return PlainTextResponse("Invalid host header.", status_code=400)
        return await call_next(request)


class OriginCheckMiddleware(BaseHTTPMiddleware):
    """Reject cross-origin browser requests on state-changing methods."""

    def __init__(self, app: ASGIApp, allowed_origins: list[str], allowed_hosts: list[str]) -> None:
        super().__init__(app)
        self.allowed_origin_hosts = {h.lower() for h in allowed_hosts}
        self.allowed_origin_hosts.update(
            (urlparse(o).hostname or "").lower() for o in allowed_origins
        )
        self.allowed_origin_hosts.discard("")

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method in _MUTATING_METHODS:
            origin = request.headers.get("origin")
            if origin == "null":
                return PlainTextResponse("Cross-origin request rejected.", status_code=403)
            if origin:
                origin_host = (urlparse(origin).hostname or "").lower()
                if origin_host not in self.allowed_origin_hosts:
                    return PlainTextResponse("Cross-origin request rejected.", status_code=403)
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        return response
