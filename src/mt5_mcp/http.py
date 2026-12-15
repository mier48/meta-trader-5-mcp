"""Read-only, loopback-only Streamable HTTP. A trusted TLS proxy or SSH handles remote access."""

import hmac

from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

from .api import Registry


def http_app(r: Registry, key: bytes) -> ASGIApp:
    if r.c.mode != "READ_ONLY" or len(key) < 32:
        raise PermissionError("http_policy")
    app = r.server.streamable_http_app(
        stateless_http=True, json_response=True, max_request_body_size=65536
    )

    async def protected(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            h = Headers(scope=scope)
            if h.get("origin") or h.get("host", "").split(":")[0] not in {"localhost", "127.0.0.1"}:
                await Response(status_code=403)(scope, receive, send)
                return
            if len(h.getlist("authorization")) != 1 or not hmac.compare_digest(
                h.get("authorization", "").encode("latin1"), b"Bearer " + key
            ):
                await Response(status_code=401, headers={"WWW-Authenticate": "Bearer"})(
                    scope, receive, send
                )
                return
        await app(scope, receive, send)

    return protected
