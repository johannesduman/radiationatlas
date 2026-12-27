"""
Security headers for all API responses.

Sets headers against sniffing, clickjacking, referrer leaks and basic
permissions. HSTS only really takes effect once Caddy terminates HTTPS;
we set it anyway (the preview runs behind TLS).

CSP for the SPA comes as a <meta> tag in the built index.html (see the
vite.config.ts plugin), not here — the API serves JSON, not HTML documents.
"""

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

# Permissions-Policy: no camera, no microphone, no autoplay, no
# USB/WebAuthn. Geolocation only for our own site: "Mein Standort"
# asks the browser only after a click, the location does not leave the device.
_PERMISSIONS_POLICY = (
    "camera=(), microphone=(), geolocation=(self), autoplay=(), "
    "usb=(), webauthn=(), interest-cohort=()"
)

# Cache-Control per API path. Data changes at most hourly (ingest);
# 5 min max-age + stale-while-revalidate keep repeat loads fresh and
# fast.
# Stable lists/aggregations:
_CACHE_LONG = "public, max-age=300, stale-while-revalidate=600"
_CACHEABLE_LONG = {
    "/api/v1/sources",
    "/api/v1/stations",  # List endpoint (with the query string as cache key)
    "/api/v1/map/stations",
    "/api/v1/map/history",
}


def _cache_control_for(path: str, method: str) -> str:
    """Cache-Control for an API path. Non-GET is always no-store."""
    if method != "GET":
        return "no-store"
    if path in _CACHEABLE_LONG:
        return _CACHE_LONG
    return "no-store"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attaches defensive HTTP headers to every response."""

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = _PERMISSIONS_POLICY
        # HSTS: 1 year, incl. subdomains, preload. Only effective under HTTPS
        # (Caddy). Harmless in the HTTP preview (the browser ignores it).
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains; preload"
        )
        # Cache-Control for the API: stable read endpoints (data changes
        # at most hourly with the ingest scheduler) may be cached briefly in the
        # browser + Caddy — this speeds up repeated
        # map loads considerably. Per-station detail + paginated measurements
        # stay no-store (low volume, always fresh).
        if request.url.path.startswith("/api/"):
            cc = _cache_control_for(request.url.path, request.method)
            response.headers["Cache-Control"] = cc
        return response
