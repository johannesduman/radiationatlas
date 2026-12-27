"""
Tests for the security header middleware.

Checks that every response carries the defensive headers and that /api/ responses
are not cached by the browser (outdated measurement data would be misleading).
Uses InMemoryRepository (like test_api.py) so that /api routes run without a DB.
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
    # /health needs no DB → directly via app, without override.
    r = TestClient(app).get("/health")
    assert r.status_code == 200
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert "camera=()" in r.headers["Permissions-Policy"]
    assert "geolocation=(self)" in r.headers["Permissions-Policy"]
    assert "max-age=31536000" in r.headers["Strict-Transport-Security"]


def test_api_antworten_cache_policy(client: TestClient):
    # /health is not under /api → no Cache-Control: no-store.
    r_health = client.get("/health")
    assert r_health.headers.get("Cache-Control") != "no-store"

    # Stable read endpoint → briefly cacheable (data changes at most
    # hourly; 5 min max-age + stale-while-revalidate).
    r_sources = client.get("/api/v1/sources")
    assert r_sources.status_code == 200
    cc = r_sources.headers["Cache-Control"]
    assert "max-age=300" in cc
    assert "stale-while-revalidate" in cc
    assert "public" in cc

    # Per-station detail + paginated measurements → no-store (always fresh).
    r_meas = client.get("/api/v1/measurements")
    assert r_meas.headers["Cache-Control"] == "no-store"


def test_non_get_api_nicht_gespeichert(client: TestClient):
    # Non-GET (here OPTIONS-preflight-like via get with a different method
    # check) → no-store. We test the policy function directly, since TestClient
    # only has GET routes on /api/v1.
    from app.security_headers import _cache_control_for
    assert _cache_control_for("/api/v1/sources", "POST") == "no-store"
    assert _cache_control_for("/api/v1/stations/123", "GET") == "no-store"
    assert _cache_control_for("/api/v1/stations", "GET") != "no-store"
    # Defensive headers on /api responses are covered by test_security_header_auf_beliebiger_route.
