"""
Tests für die Security-Header-Middleware.

Prüft, dass jede Antwort die defensive Header trägt und /api/-Antworten
nicht vom Browser gecacht werden (veraltete Messdaten wären irreführend).
Nutzt InMemoryRepository (wie test_api.py), damit /api-Routen ohne DB laufen.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.api.v1.deps import InMemoryRepository, get_repository


@pytest.fixture
def client() -> TestClient:
    app.dependency_overrides[get_repository] = lambda: InMemoryRepository()
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_security_header_auf_beliebiger_route():
    # /health braucht keine DB → direkt über app, ohne Override.
    r = TestClient(app).get("/health")
    assert r.status_code == 200
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert "camera=()" in r.headers["Permissions-Policy"]
    assert "geolocation=(self)" in r.headers["Permissions-Policy"]
    assert "max-age=31536000" in r.headers["Strict-Transport-Security"]


def test_api_antworten_cache_policy(client: TestClient):
    # /health liegt nicht unter /api → kein Cache-Control: no-store.
    r_health = client.get("/health")
    assert r_health.headers.get("Cache-Control") != "no-store"

    # Stabiler Lese-Endpoint → kurz cacheable (Daten ändern sich
    # höchstens stündlich; 5 min max-age + stale-while-revalidate).
    r_sources = client.get("/api/v1/sources")
    assert r_sources.status_code == 200
    cc = r_sources.headers["Cache-Control"]
    assert "max-age=300" in cc
    assert "stale-while-revalidate" in cc
    assert "public" in cc

    # Per-Station-Detail + paginierte Messungen → no-store (immer frisch).
    r_meas = client.get("/api/v1/measurements")
    assert r_meas.headers["Cache-Control"] == "no-store"


def test_non_get_api_nicht_gespeichert(client: TestClient):
    # Nicht-GET (hier OPTIONS-Preflight-artig via get mit anderem Method-
    # Check) → no-store. Wir prüfen die Policy-Funktion direkt, da TestClient
    # nur GET-Routen auf /api/v1 hat.
    from app.security_headers import _cache_control_for
    assert _cache_control_for("/api/v1/sources", "POST") == "no-store"
    assert _cache_control_for("/api/v1/stations/123", "GET") == "no-store"
    assert _cache_control_for("/api/v1/stations", "GET") != "no-store"
    # Defensive Header auf /api-Antworten deckt test_security_header_auf_beliebiger_route.
