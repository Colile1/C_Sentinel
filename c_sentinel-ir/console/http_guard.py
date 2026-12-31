"""
http_guard.py - response headers and a size limit on every request.

The content security policy lets the page load only its own files, so even if
untrusted text were ever rendered unescaped, the browser would refuse to run a
script or send data elsewhere.

Author: Colile
"""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

# The page sets some widths and colours in style attributes, which need
# style-src-attr; style blocks and other sites' stylesheets stay blocked.
_POLICY = "; ".join((
    "default-src 'none'",
    "script-src 'self'",
    "style-src 'self'",
    "style-src-attr 'unsafe-inline'",
    "font-src 'self'",
    "img-src 'self' data:",
    "connect-src 'self'",
    "form-action 'self'",
    "base-uri 'none'",
    "frame-ancestors 'none'",
))
_HEADERS = {
    "Content-Security-Policy": _POLICY,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=()",
}

# FastAPI's own documentation page loads its script from another site. It exists
# only when the console runs locally.
_DOCS_PATHS = ("/docs", "/redoc")

# The largest thing the console is ever sent is an incident's description.
MAX_BODY_BYTES = 32 * 1024


class HttpGuardMiddleware(BaseHTTPMiddleware):
    """
    Purpose: refuse an oversized body and add the security headers.
    Inputs:  the ASGI app.
    Output:  a middleware that otherwise leaves requests and responses alone.
    """

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        """Purpose: guard one request. Inputs: request, the next handler.
        Output: the response with the headers added, or a 413."""
        if _body_too_large(request):
            response: Response = JSONResponse(
                {"error": "TOO_LARGE", "message": "The request is too large.", "details": {}},
                status_code=413,
            )
        else:
            response = await call_next(request)
        if not request.url.path.startswith(_DOCS_PATHS):
            response.headers.update(_HEADERS)
        return response


def _body_too_large(request: Request) -> bool:
    """
    Purpose: judge a body by its declared size, before reading any of it.
    Inputs:  request - the incoming request.
    Output:  True when it is over the limit or its size is not declared, which
             no browser does with the JSON this page sends.
    """
    if "transfer-encoding" in request.headers:
        return True
    length = request.headers.get("content-length", "0")
    return not length.isdigit() or int(length) > MAX_BODY_BYTES
