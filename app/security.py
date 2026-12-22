"""Response headers, and a ceiling on how much anyone can send.

The content policy is the useful part. Scripts run only with a nonce that is
new on every response, so text out of somebody's PDF cannot become code even if
an escape were missed. `default-src 'none'` and `connect-src 'self'` mean the
page is unable to send results anywhere else, not merely promising not to.
"""
from __future__ import annotations

import secrets

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_FIXED = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Strict-Transport-Security": "max-age=31536000",
}


def _policy(nonce: str) -> str:
    return "; ".join((
        "default-src 'none'", f"script-src 'nonce-{nonce}'",
        "style-src 'self' 'unsafe-inline'", "img-src 'self' data:",
        "font-src 'self'", "media-src 'self'", "connect-src 'self'",
        "worker-src 'self'", "form-action 'self'", "base-uri 'none'",
        "frame-ancestors 'none'"))


#: The OCR worker runs with the policy sent alongside its own script. It loads
#: its engine with importScripts, which cannot carry a nonce, and compiles
#: WebAssembly. It still cannot reach any other site.
_OCR = "/static/ocr/"
_OCR_POLICY = ("default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; "
               "connect-src 'self'")


class Guard:
    def __init__(self, app: ASGIApp, max_body: int) -> None:
        self.app, self.max_body = app, max_body

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        nonce = secrets.token_urlsafe(18)
        scope.setdefault("state", {})["nonce"] = nonce
        static = scope["path"].startswith("/static/")
        # Uptime monitors and link previews ask with HEAD before they GET.
        head = scope["method"] == "HEAD"
        if head:
            scope["method"] = "GET"

        async def guarded(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in _FIXED.items():
                    headers[name] = value
                headers["Content-Security-Policy"] = (
                    _OCR_POLICY if scope["path"].startswith(_OCR) else _policy(nonce))
                if static:
                    headers.setdefault("Cache-Control", "public, max-age=86400")
                else:
                    # Results must not be left in a shared browser's cache.
                    headers["Cache-Control"] = "no-store"
            elif head and message["type"] == "http.response.body":
                message = {**message, "body": b""}
            await send(message)

        if scope["method"] in ("POST", "PUT", "PATCH"):
            # The server in front of this holds a client to the length it
            # declares, so checking the declaration is enough to bound memory.
            declared = Headers(scope=scope).get("content-length")
            if declared is None or not declared.isdigit():
                refuse = PlainTextResponse("Length required", 411)
            elif int(declared) > self.max_body:
                refuse = PlainTextResponse("That upload is too large.", 413)
            else:
                refuse = None
            if refuse is not None:
                await refuse(scope, receive, guarded)
                return
        await self.app(scope, receive, guarded)
