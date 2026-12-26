"""
Sicherheits-Header für alle API-Antworten.

Setzt Header gegen Sniffing, Clickjacking, Referrer-Leak und grundlegende
Permissions. HSTS greift erst richtig, sobald Caddy HTTPS terminiert;
wir setzen es trotzdem (Preview läuft hinter TLS).

CSP für die SPA kommt als <meta>-Tag im gebauten index.html (siehe
vite.config.ts-Plugin), nicht hier — die API liefert JSON, keine HTML-Dokumente.
"""

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

# Permissions-Policy: keine Kamera, kein Mikro, kein Autoplay, keine
# USB/WebRTC/Beacons. Geolocation nur fuer die eigene Seite: "Mein Standort"
# fragt den Browser erst nach einem Klick, der Ort verlaesst das Geraet nicht.
_PERMISSIONS_POLICY = (
    "camera=(), microphone=(), geolocation=(self), autoplay=(), "
    "usb=(), webauthn=(), interest-cohort=()"
)

# Cache-Control je API-Pfad. Daten ändern sich höchstens stündlich (Ingest);
# 5 min max-age + stale-while-revalidate halten Wiederhol-Ladungen frisch und
# schnell.
# Stabile Listen/Aggregationen:
_CACHE_LONG = "public, max-age=300, stale-while-revalidate=600"
_CACHEABLE_LONG = {
    "/api/v1/sources",
    "/api/v1/stations",  # Listen-Endpoint (mit Querystring als Cache-Key)
    "/api/v1/map/stations",
    "/api/v1/map/history",
}


def _cache_control_for(path: str, method: str) -> str:
    """Cache-Control für einen API-Pfad. Nicht-GET immer no-store."""
    if method != "GET":
        return "no-store"
    if path in _CACHEABLE_LONG:
        return _CACHE_LONG
    return "no-store"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Hängt defensive HTTP-Header an jede Antwort."""

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = _PERMISSIONS_POLICY
        # HSTS: 1 Jahr, inkl. Subdomains, Preload. Wirksam erst unter HTTPS
        # (Caddy). Im HTTP-Preview harmlos (Browser ignoriert es).
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains; preload"
        )
        # Cache-Control für API: stabile Lese-Endpoints (Daten ändern sich
        # höchstens stündlich mit dem Ingest-Scheduler) dürfen kurz im Browser
        # + Caddy zwischengespeichert werden — das beschleunigt wiederholte
        # Karten-Ladungen deutlich. Per-Station-Detail + paginierte Messungen
        # bleiben no-store (geringes Volumen, immer frisch).
        if request.url.path.startswith("/api/"):
            cc = _cache_control_for(request.url.path, request.method)
            response.headers["Cache-Control"] = cc
        return response
