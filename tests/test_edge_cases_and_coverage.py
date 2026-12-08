"""Comprehensive edge-case tests for AI Engine, Location Service, RBAC, and API error handling."""

from __future__ import annotations

import json
from unittest.mock import patch

from humannet.ai import NeedInterpreterAI, RiskUrgencyAI, SafetyGuardianAI
from humannet.services.auth_service import validate_and_mask_gov_id
from humannet.services.location_service import (
    fetch_navigation_route,
    forward_geocode_address,
    is_in_same_area,
    normalize_pincode,
    reverse_geocode_coords,
    validate_location_fields,
)


def test_need_interpreter_all_categories_and_mocked_llm():
    ai = NeedInterpreterAI()

    empty_res = ai.interpret("   ")
    assert empty_res.need_type
    assert empty_res.confidence >= 0.5

    sign_req = ai.interpret("Need sign language interpreter for deaf elder for 30 minutes in Tamil")
    assert "sign_language" in sign_req.accessibility_needs
    assert sign_req.duration_minutes == 30
    assert sign_req.language_preference == "Tamil/English"

    repair_req = ai.interpret("Water pipe leak and short circuit electrician needed urgently")
    assert repair_req.need_type in ("repair_trade", "disaster_relief")

    food_req = ai.interpret("Homeless stranded traveler needs warm meal food bank and night shelter")
    assert food_req.need_type == "food_shelter"

    biz_req = ai.interpret("Small shop owner needs 2 hours volunteer accounting inventory billing")
    assert biz_req.need_type == "business_volunteer"
    assert biz_req.duration_minutes == 120

    # Mocked LLM enrichment overrides fields cleanly
    llm_json = json.dumps({
        "need_type": "transport",
        "tasks": ["Wheelchair pickup", "Hospital drop"],
        "urgency_hint": "urgent",
        "female_helper_preferred": True,
    })
    with patch("humannet.ai.need_interpreter.call_optional_llm", return_value=(llm_json, "Gemini (mock)")):
        enriched = ai.interpret("Need ride to clinic")
        assert enriched.need_type == "transport"
        assert enriched.tasks == ["Wheelchair pickup", "Hospital drop"]
        assert enriched.urgency_hint == "urgent"
        assert enriched.female_helper_preferred is True
        assert enriched.provider == "Gemini (mock)"

    # Malformed LLM response falls back safely
    with patch("humannet.ai.need_interpreter.call_optional_llm", return_value=("not-json", "Gemini (mock)")):
        fallback = ai.interpret("Need study buddy for maths exam")
        assert fallback.need_type == "study_help"


def test_risk_triage_yellow_and_safety_guardian_branches():
    interp = NeedInterpreterAI()
    risk_ai = RiskUrgencyAI()

    yellow_text = "Need medicine pickup today from pharmacy"
    yellow = risk_ai.assess(yellow_text, interp.interpret(yellow_text))
    assert yellow.risk_tier in ("YELLOW", "ORANGE")

    guardian = SafetyGuardianAI()
    harass = guardian.scan_text("Come alone to isolated hotel room")
    assert harass.verdict == "BLOCKED"
    assert "HARASSMENT_OR_UNSAFE_MEET" in harass.threat_categories

    prohibited = guardian.scan_text("Need help to buy drugs and weapon")
    assert prohibited.verdict == "BLOCKED"
    assert prohibited.severity == "CRITICAL"

    allowed_contact = guardian.scan_text("Call 9811223344", allow_personal_contact=True)
    assert allowed_contact.verdict == "SAFE"
    assert "9811223344" in allowed_contact.redacted_text


def test_location_service_validation_geocoding_and_routing():
    assert normalize_pincode(" 221 001 ") == "221001"
    ok_full, err_full = validate_location_fields({"country": "India"}, require_full=True)
    assert ok_full is False and "required" in err_full

    ok_lat, _ = validate_location_fields({"lat": "bad", "lng": 77.2})
    assert ok_lat is False

    ok_intl, _ = validate_location_fields({"country": "United States", "pincode": "10001"}, require_full=False)
    assert ok_intl is True

    # Mocked online Nominatim reverse geocode
    osm_rev = {
        "address": {
            "city": "Varanasi",
            "state_district": "Varanasi",
            "state": "Uttar Pradesh",
            "country": "India",
            "postcode": "221001",
            "suburb": "Lanka",
        }
    }
    with patch("humannet.services.location_service._nominatim_get", return_value=osm_rev):
        rev = reverse_geocode_coords(25.2811, 82.9911)
        assert rev["city"] == "Banaras"
        assert rev["source"] == "osm_nominatim"

    # Raw GPS fallback outside known hubs
    with patch("humannet.services.location_service._nominatim_get", return_value=None):
        raw_rev = reverse_geocode_coords(15.1234, 74.5678)
        assert raw_rev["source"] == "raw_gps"

    # Deterministic forward geocode fallback for unknown town
    with patch("humannet.services.location_service._nominatim_get", return_value=None):
        fwd = forward_geocode_address(country="India", state="Bihar", district="Gaya", city="Bodh Gaya", pincode="824231")
        assert fwd["source"] == "deterministic_fallback"
        assert fwd["pincode"] == "824231"

    # Area isolation checks
    assert is_in_same_area({"pincode": "221001", "lat": 25.3, "lng": 82.9}, {"pincode": "221001", "lat": 10.0, "lng": 10.0}) is True
    assert is_in_same_area({"district": "Varanasi", "state": "UP", "lat": 25.3, "lng": 82.9}, {"district": "Varanasi", "state": "UP", "lat": 10.0, "lng": 10.0}) is True
    assert is_in_same_area({"city": "Jaipur", "state": "Rajasthan", "lat": 26.9, "lng": 75.7}, {"city": "Delhi", "state": "Delhi", "lat": 28.6, "lng": 77.2}) is False

    # Mocked OSRM route + walking profile fallback
    osrm_resp = {
        "code": "Ok",
        "routes": [{
            "distance": 1250.5,
            "duration": 180.0,
            "geometry": {"coordinates": [[77.2185, 28.6280], [77.2140, 28.6245]]},
            "legs": [{"steps": [{"maneuver": {"type": "turn", "modifier": "left"}, "name": "Janpath", "distance": 400, "duration": 60}]}],
        }],
    }
    with patch("humannet.services.location_service._nominatim_get", return_value=osrm_resp):
        route = fetch_navigation_route(28.6280, 77.2185, 28.6245, 77.2140, profile="walking")
        assert route["provider"] == "osrm"
        assert route["profile"] == "foot"
        assert "Janpath" in route["steps"][0]["instruction"]


def test_gov_id_formats_and_assistant_intents(requester_client):
    assert validate_and_mask_gov_id("PAN", "abcde1234f")[0] is True
    assert validate_and_mask_gov_id("PAN", "INVALID")[0] is False
    assert validate_and_mask_gov_id("Driving License", "DL0120201234")[0] is True
    assert validate_and_mask_gov_id("Voter ID", "123")[0] is False
    assert validate_and_mask_gov_id("Aadhaar", "")[0] is False

    for msg, expected_intent in (
        ("How does 4-digit PIN security work?", "pin_and_security"),
        ("Check my GPS location and pincode", "gps_and_location"),
        ("How to create a help request via SMS?", "workflow_help"),
        ("Namaste bhai", "general_help"),
    ):
        res = requester_client.post("/api/ai/assistant", json={"message": msg})
        assert res.status_code == 200
        assert res.get_json()["intent"] == expected_intent


def test_api_error_handlers_and_rbac_edge_cases(client, requester_client, captain_client, admin_client):
    # Auth me & logout
    assert client.get("/api/auth/me").get_json()["authenticated"] is False
    assert requester_client.get("/api/auth/me").get_json()["authenticated"] is True
    assert requester_client.post("/api/auth/logout").status_code == 200
    assert requester_client.get("/api/auth/me").get_json()["authenticated"] is False

    # Re-login requester for subsequent checks
    assert requester_client.post("/api/auth/login", json={"portal": "requester", "phone": "9811004102", "password": "User@123"}).status_code == 200

    # 404, 405 & 413 JSON API error handlers
    assert client.get("/api/does-not-exist").status_code == 404
    assert client.delete("/api/health").status_code == 405
    oversized = client.post("/api/auth/login", data="x" * (300 * 1024), content_type="application/json")
    assert oversized.status_code == 413

    # Invalid OTP & invalid reset OTP
    assert client.post("/api/auth/verify-mobile-otp", json={"phone": "9811004102", "otp": "000000"}).status_code == 400
    assert client.post("/api/auth/reset-password", json={"phone": "9811004102", "otp": "000000", "new_password": "ValidPassword1"}).status_code == 400

    # Validation edge cases on requests & helpers
    assert requester_client.post("/api/requests/analyze", json={"raw_text": "   "}).status_code == 400
    assert requester_client.post("/api/requests/2/assign", json={"helper_id": "abc"}).status_code == 400
    assert requester_client.post("/api/requests/99999/assign", json={"helper_id": 3}).status_code == 404
    assert requester_client.post("/api/requests/2/assign", json={"helper_id": 1}).status_code == 400  # user 1 is not a captain
    assert requester_client.post("/api/requests/2/complete", json={"stars": 5}).status_code == 400  # no helper assigned yet

    assert captain_client.post("/api/requests/2/accept").status_code == 200
    # Captain cannot resolve SOS (only requester/guardian/admin)
    assert captain_client.post("/api/requests/2/sos/resolve").status_code == 403
    # Empty chat message rejected
    assert requester_client.post("/api/requests/2/messages", json={"content": ""}).status_code == 400
    # Invalid coordinates on live-trip rejected
    assert captain_client.post("/api/requests/2/live-trip", json={"lat": 200, "lng": 77}).status_code == 400

    # Safety report & admin report status validation
    assert requester_client.post("/api/safety/report", json={"description": ""}).status_code == 400
    assert admin_client.patch("/api/admin/reports/1", json={"status": "BOGUS"}).status_code == 400
    assert admin_client.patch("/api/admin/reports/99999", json={"status": "RESOLVED"}).status_code == 404
    assert admin_client.patch("/api/helpers/99999/availability", json={"is_available": False}).status_code == 404
