"""Tests for database indexes, caching, gzip/cache headers, modular assets, and WCAG accessibility."""

from __future__ import annotations

import gzip
from unittest.mock import patch

from humannet.database import db_session
from humannet.services import location_service


def test_database_indexes_created(app):
    with db_session(app.config["DB_PATH"]) as conn:
        user_idx = {r["name"] for r in conn.execute("PRAGMA index_list(users)").fetchall()}
        req_idx = {r["name"] for r in conn.execute("PRAGMA index_list(help_requests)").fetchall()}
        msg_idx = {r["name"] for r in conn.execute("PRAGMA index_list(messages)").fetchall()}
        sms_idx = {r["name"] for r in conn.execute("PRAGMA index_list(sms_logs)").fetchall()}

    assert "idx_users_phone_raw" in user_idx
    assert "idx_users_role_avail_loc" in user_idx
    assert "idx_users_humannet_code" in user_idx
    assert "idx_requests_status_loc" in req_idx
    assert "idx_requests_requester" in req_idx
    assert "idx_requests_helper" in req_idx
    assert "idx_messages_request_id" in msg_idx
    assert "idx_sms_recipient" in sms_idx


def test_geocoding_and_routing_lru_cache_hits():
    location_service._reverse_geocode_cached.cache_clear()
    location_service._forward_geocode_cached.cache_clear()
    location_service._fetch_navigation_route_cached.cache_clear()

    with patch("humannet.services.location_service._nominatim_get", return_value=None) as mock_net:
        location_service.reverse_geocode_coords(19.07601, 72.87771)
        location_service.reverse_geocode_coords(19.07602, 72.87772)
        assert mock_net.call_count == 1

    with patch("humannet.services.location_service._nominatim_get", return_value=None) as mock_net:
        location_service.forward_geocode_address(country="India", state="Goa", district="North Goa", city="Panaji", pincode="403001")
        location_service.forward_geocode_address(country="India", state="Goa", district="North Goa", city="Panaji", pincode="403001")
        assert mock_net.call_count == 1

    with patch("humannet.services.location_service._nominatim_get", return_value=None) as mock_net:
        location_service.fetch_navigation_route(28.6280, 77.2185, 28.6245, 77.2140, profile="driving")
        location_service.fetch_navigation_route(28.6280, 77.2185, 28.6245, 77.2140, profile="driving")
        assert mock_net.call_count == 1


def test_gzip_compression_and_cache_control_headers(client, requester_client):
    resp = client.get("/", headers={"Accept-Encoding": "gzip"})
    assert resp.status_code == 200
    assert resp.headers.get("Content-Encoding") == "gzip"
    html = gzip.decompress(resp.data).decode("utf-8")
    assert "HumanNet" in html

    api_resp = requester_client.get("/api/health")
    assert api_resp.headers.get("Cache-Control") == "no-store, max-age=0"

    static_resp = client.get("/static/css/style.css")
    assert static_resp.status_code == 200
    assert "max-age=" in (static_resp.headers.get("Cache-Control") or "")


def test_wcag_accessibility_and_modular_frontend_assets(client):
    resp = client.get("/")
    html = resp.data.decode("utf-8")
    csp = resp.headers.get("Content-Security-Policy", "")
    # Strict CSP: no 'unsafe-inline' in script-src and zero inline event handlers in HTML
    script_src = [d for d in csp.split(";") if "script-src" in d][0]
    assert "'unsafe-inline'" not in script_src
    for inline_attr in ("onclick=", "onsubmit=", "onchange=", "oninput=", "onkeydown="):
        assert inline_attr not in html

    # Complete ARIA tablist/tabpanel associations
    assert 'aria-controls="tab-overview"' in html
    assert 'aria-labelledby="tab-btn-overview"' in html
    assert 'aria-controls="portal-requester"' in html
    assert 'aria-labelledby="portal-tab-requester"' in html
    # Accessibility toggles & live regions
    assert 'id="a11y-text-btn"' in html
    assert 'id="a11y-contrast-btn"' in html
    assert 'aria-live="polite"' in html
    assert 'aria-live="assertive"' in html
    # Deferred modular JS assets
    for script_name in ("gps-nav.js", "app.js", "auth.js", "maps.js", "missions.js", "events.js"):
        assert script_name in html
        res = client.get(f"/static/js/{script_name}")
        assert res.status_code == 200

    css = client.get("/static/css/style.css").data.decode("utf-8")
    assert "@media (prefers-reduced-motion: reduce)" in css
    assert "body.high-contrast" in css
    assert "body.large-text" in css
    assert ":focus-visible" in css
