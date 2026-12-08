"""Tests for DB persistence across restarts, duplicate phone blocking, Pan-India location, GPS auto-city, AI Assistant & security."""

from __future__ import annotations

from humannet import create_app


def test_persistence_across_restarts_and_duplicate_phone_blocked(tmp_path):
    db_file = tmp_path / "persist_humannet.db"
    cfg = {"TESTING": True, "DB_PATH": str(db_file), "SECRET_KEY": "persist-secret"}

    app1 = create_app(cfg)
    c1 = app1.test_client()

    # Register Requester in Jaipur, Rajasthan (not one of the old 4 hardcoded cities!)
    otp_req = c1.post("/api/auth/send-mobile-otp", json={"phone": "9829011223", "check_unique": True})
    assert otp_req.status_code == 200
    su = c1.post(
        "/api/auth/signup",
        json={
            "name": "Aarav Sharma",
            "phone": "9829011223",
            "otp_code": otp_req.get_json()["demo_otp"],
            "password": "JaipurUser@1",
            "country": "India",
            "state": "Rajasthan",
            "district": "Jaipur",
            "city": "Jaipur",
            "pincode": "302001",
            "role": "requester",
        },
    )
    assert su.status_code == 201
    su_user = su.get_json()["user"]
    assert su_user["country"] == "India"
    assert su_user["state"] == "Rajasthan"
    assert su_user["district"] == "Jaipur"
    assert su_user["city"] == "Jaipur"
    assert su_user["pincode"] == "302001"

    # Duplicate mobile number must be rejected on OTP check & signup & captain registration
    dup_otp = c1.post("/api/auth/send-mobile-otp", json={"phone": "9829011223", "check_unique": True})
    assert dup_otp.status_code == 409
    dup_su = c1.post(
        "/api/auth/signup",
        json={
            "name": "Duplicate User",
            "phone": "9829011223",
            "password": "AnotherPass@1",
            "require_otp": False,
        },
    )
    assert dup_su.status_code == 409

    # Register Captain in Jaipur
    otp_cap = c1.post("/api/auth/send-mobile-otp", json={"phone": "9829044556", "check_unique": True})
    assert otp_cap.status_code == 200
    cap_reg = c1.post(
        "/api/helpers/register",
        json={
            "name": "Dr. Meenakshi Rathore",
            "phone": "9829044556",
            "otp_code": otp_cap.get_json()["demo_otp"],
            "password": "JaipurCap@1",
            "country": "India",
            "state": "Rajasthan",
            "district": "Jaipur",
            "city": "Jaipur",
            "pincode": "302001",
            "gov_id_type": "Aadhaar",
            "gov_id_number": "998877665544",
            "gov_id_doc_name": "aadhaar_jaipur.pdf",
            "selfie_verified": True,
        },
    )
    assert cap_reg.status_code == 201
    cap_code = cap_reg.get_json()["humannet_code"]

    # Simulate full server shutdown & restart with a fresh Flask app instance pointing to same DB
    app2 = create_app(cfg)
    c2 = app2.test_client()

    req_login = c2.post(
        "/api/auth/login",
        json={"portal": "requester", "phone": "9829011223", "password": "JaipurUser@1"},
    )
    assert req_login.status_code == 200
    assert req_login.get_json()["user"]["pincode"] == "302001"

    # Captain login works both with HumanNet Code and with Mobile + Password alone
    cap_login_no_code = c2.post(
        "/api/auth/login",
        json={"portal": "captain", "phone": "9829044556", "password": "JaipurCap@1"},
    )
    assert cap_login_no_code.status_code == 200
    assert cap_login_no_code.get_json()["user"]["humannet_code"] == cap_code

    # Area-only Captain visibility: Jaipur Requester sees ONLY Jaipur Captain, NOT Delhi/Banaras Captains
    helpers_res = c2.get("/api/helpers")
    assert helpers_res.status_code == 200
    helpers = helpers_res.get_json()["helpers"]
    assert len(helpers) == 1
    assert helpers[0]["name"] == "Dr. Meenakshi Rathore"
    assert helpers[0]["city"] == "Jaipur"


def test_gps_auto_updates_city_and_area_captains(requester_client):
    # Initially Ramesh is in Delhi -> sees ONLY Delhi Captains
    del_caps = requester_client.get("/api/helpers").get_json()["helpers"]
    assert len(del_caps) >= 5
    assert all(c["city"] == "Delhi" for c in del_caps)

    # User moves / turns on GPS in Banaras -> location & area Captains auto-update!
    gps_res = requester_client.post(
        "/api/users/gps",
        json={"gps_enabled": True, "lat": 25.3025, "lng": 82.9945},
    )
    assert gps_res.status_code == 200
    updated_user = gps_res.get_json()["user"]
    assert updated_user["city"] == "Banaras"
    assert updated_user["state"] == "Uttar Pradesh"

    bns_caps = requester_client.get("/api/helpers").get_json()["helpers"]
    assert len(bns_caps) >= 3
    assert all(c["city"] == "Banaras" for c in bns_caps)


def test_ai_assistant_fast_and_accurate_replies(requester_client, captain_client):
    # Hinglish area captain query
    r1 = requester_client.post("/api/ai/assistant", json={"message": "Mere area me kitne Captains hain?"})
    assert r1.status_code == 200
    d1 = r1.get_json()
    assert d1["ok"] is True
    assert d1["intent"] == "area_captains"
    assert "Captain" in d1["reply"]

    # Nearest hospital query
    r2 = requester_client.post("/api/ai/assistant", json={"message": "Nearest hospital and police station"})
    assert r2.status_code == 200
    assert "Hospital" in r2.get_json()["reply"] or "Police" in r2.get_json()["reply"]

    # First-aid emergency query
    r3 = requester_client.post("/api/ai/assistant", json={"message": "Papa fell and chest pain first aid"})
    assert r3.status_code == 200
    assert "112" in r3.get_json()["reply"]

    # Captain asking PIN must NOT leak requester's secret PIN
    r4 = captain_client.post("/api/ai/assistant", json={"message": "What is the 4-digit PIN?"})
    assert r4.status_code == 200
    assert "start_pin_plain" not in r4.get_json()["reply"]

    # Empty message rejected
    r5 = requester_client.post("/api/ai/assistant", json={"message": "   "})
    assert r5.status_code == 400


def test_security_headers_input_validation_and_accessibility_ui(client, requester_client):
    page = client.get("/")
    assert page.status_code == 200
    assert page.headers.get("X-Content-Type-Options") == "nosniff"
    assert page.headers.get("X-Frame-Options") == "DENY"
    assert "Content-Security-Policy" in page.headers

    # Accessibility & UI requirements present; hardcoded 4-city topbar dropdown removed
    html = page.data.decode("utf-8")
    assert 'class="skip-link"' in html
    assert "global-city-select" not in html
    assert "captain-city-filter" not in html
    assert "gps-power-btn" in html
    assert "Map Symbol Legend" in html
    assert "ai-chat-box" in html
    assert "req-su-pincode" in html
    assert "cg-pincode" in html

    # XSS escape helper present in app.js
    js = client.get("/static/js/app.js").data.decode("utf-8")
    assert "function escapeHtml" in js

    # Out-of-bounds GPS coordinates rejected
    bad_gps = requester_client.post("/api/users/gps", json={"lat": 120.5, "lng": 77.2})
    assert bad_gps.status_code == 400

    # Invalid Indian pincode rejected on location resolve
    bad_pin = client.post("/api/location/resolve", json={"country": "India", "pincode": "123"})
    assert bad_pin.status_code == 400


def test_navigation_routing_and_live_gps_controls(client, requester_client):
    # Unauthenticated routing blocked
    assert client.get("/api/navigation/route?start_lat=28.6&start_lng=77.2&end_lat=28.62&end_lng=77.22").status_code == 401

    # Valid route returns geometry, distance_m, duration_s and steps
    route = requester_client.get(
        "/api/navigation/route?start_lat=28.6280&start_lng=77.2185&end_lat=28.6245&end_lng=77.2140&profile=driving"
    )
    assert route.status_code == 200
    r_data = route.get_json()
    assert r_data["ok"] is True
    assert r_data["distance_m"] > 0
    assert r_data["duration_s"] > 0
    assert len(r_data["geometry"]) >= 2
    assert len(r_data["steps"]) >= 1

    # Invalid coordinates rejected
    bad_route = requester_client.get(
        "/api/navigation/route?start_lat=95.0&start_lng=77.2&end_lat=28.62&end_lng=77.22"
    )
    assert bad_route.status_code == 400

    # CSP allows OSRM and UI includes LiveGpsNavigator & floating controls
    page = client.get("/")
    csp = page.headers.get("Content-Security-Policy", "")
    assert "https://router.project-osrm.org" in csp
    html = page.data.decode("utf-8")
    assert "gps-nav.js" in html
    assert "nav-dest-select" in html
    assert "Start Navigation" in html
    assert "Stop Navigation" in html

    nav_js = client.get("/static/js/gps-nav.js").data.decode("utf-8")
    assert "navigator.geolocation.getCurrentPosition" in nav_js
    assert "navigator.geolocation.watchPosition" in nav_js
    assert "navigator.geolocation.clearWatch" in nav_js
    assert "LiveGpsNavigator" in nav_js
