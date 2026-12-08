"""Tests for HumanNet Field Shield Security: Mobile OTP, ID Proof, GPS Isolation, PIN & SOS."""

from __future__ import annotations

from humannet.services.security import SecurityService


def test_unauthenticated_endpoints_locked(client):
    assert client.get("/api/requests").status_code == 401
    assert client.get("/api/helpers").status_code == 401
    assert client.get("/api/admin/overview").status_code == 401


def test_mobile_otp_signup_forgot_and_profile_locking(app, client, requester_client, captain_client):
    c_new = app.test_client()

    # Signup without mobile OTP must be rejected
    no_otp = c_new.post(
        "/api/auth/signup",
        json={"name": "Rohan Gupta", "phone": "9899112233", "password": "MyPass123", "city": "Banaras"},
    )
    assert no_otp.status_code == 400

    # Send 6-digit Mobile OTP -> Verify -> Sign Up succeeds
    otp_res = c_new.post("/api/auth/send-mobile-otp", json={"phone": "9899112233"})
    assert otp_res.status_code == 200
    mobile_otp = otp_res.get_json()["demo_otp"]

    su = c_new.post(
        "/api/auth/signup",
        json={
            "name": "Rohan Gupta",
            "phone": "9899112233",
            "otp_code": mobile_otp,
            "password": "MyPass123",
            "city": "Banaras",
            "role": "requester",
        },
    )
    assert su.status_code == 201
    assert su.get_json()["user"]["city"] == "Banaras"
    assert su.get_json()["user"]["humannet_code"].startswith("HN-REQ-")

    # Forgot password OTP reset flow
    fp = c_new.post("/api/auth/forgot-password", json={"phone": "9899112233"})
    assert fp.status_code == 200
    reset_otp = fp.get_json()["demo_otp"]

    rp = c_new.post(
        "/api/auth/reset-password",
        json={"phone": "9899112233", "otp": reset_otp, "new_password": "NewPass456"},
    )
    assert rp.status_code == 200
    relogin = c_new.post("/api/auth/login", json={"portal": "requester", "phone": "9899112233", "password": "NewPass456"})
    assert relogin.status_code == 200

    # Captain login requires HumanNet Code + Mobile + Password
    bad_cap = client.post(
        "/api/auth/login",
        json={"portal": "captain", "humannet_code": "HN-CAP-999", "phone": "9811003011", "password": "Captain@123"},
    )
    assert bad_cap.status_code == 401

    # Profile locking checks
    assert requester_client.get("/api/admin/overview").status_code == 403
    assert captain_client.get("/api/admin/overview").status_code == 403
    assert captain_client.patch("/api/helpers/4/availability", json={"is_available": False}).status_code == 403
    assert captain_client.patch("/api/helpers/3/availability", json={"is_available": True}).status_code == 200
    assert requester_client.get("/api/requests/1").status_code == 403


def test_banaras_gps_isolation_and_area_specific_sms_dispatch(app, captain_client):
    # Log in as Banaras Requester Suman Mishra (9811009910)
    bns_req = app.test_client()
    assert bns_req.post("/api/auth/login", json={"portal": "requester", "phone": "9811009910", "password": "User@123"}).status_code == 200

    # Log in as Banaras Captain Dr. Alok Tiwari (HN-CAP-907)
    bns_cap = app.test_client()
    assert bns_cap.post(
        "/api/auth/login",
        json={"portal": "captain", "humannet_code": "HN-CAP-907", "phone": "9811009901", "password": "Captain@123"},
    ).status_code == 200

    # Banaras Requester creates request with Banaras GPS
    res = bns_req.post(
        "/api/requests",
        json={
            "raw_text": "Lanka BHU ke paas elderly care aur medicine support chahiye",
            "city": "Banaras",
            "gps_enabled": True,
            "lat": 25.2850,
            "lng": 82.9920,
        },
    )
    assert res.status_code == 201
    data = res.get_json()
    assert data["request"]["city"] == "Banaras"
    matched_cities = {m["city"] for m in data["matches"]}
    assert matched_cities == {"Banaras"}

    # ONLY Banaras Captains received SMS alerts (no Delhi Captains)
    sms_cities = {a["city"] for a in data["captain_sms_alerts"]}
    assert sms_cities == {"Banaras"}

    # Banaras Captain sees the request; Delhi Captain (captain_client) does NOT see Banaras request
    bns_list = [r["id"] for r in bns_cap.get("/api/requests").get_json()["requests"]]
    del_list = [r["id"] for r in captain_client.get("/api/requests").get_json()["requests"]]
    assert data["request"]["id"] in bns_list
    assert data["request"]["id"] not in del_list

    # Resources map filtered for Banaras returns ONLY Banaras hubs
    bns_res = bns_req.get("/api/resources?city=Banaras").get_json()["resources"]
    assert len(bns_res) >= 5
    assert all(r["city"] == "Banaras" for r in bns_res)


def test_bidirectional_sms_captain_accept_and_4digit_pin_flow(requester_client, captain_client):
    res = requester_client.post(
        "/api/requests",
        json={
            "raw_text": "Need help with government pension form at home",
            "city": "Delhi",
            "lat": 28.6280,
            "lng": 77.2185,
        },
    )
    assert res.status_code == 201
    req_id = res.get_json()["request"]["id"]
    assert len(res.get_json()["captain_sms_alerts"]) >= 1

    acc = captain_client.post(f"/api/requests/{req_id}/accept")
    assert acc.status_code == 200
    assert "start_pin" not in acc.get_json()["request"]

    cap_view = captain_client.get(f"/api/requests/{req_id}").get_json()
    assert "start_pin" not in cap_view["request"]

    req_view = requester_client.get(f"/api/requests/{req_id}").get_json()
    start_pin = req_view["request"]["start_pin"]
    assert len(start_pin) == 4 and start_pin.isdigit()

    sms_inbox = requester_client.get("/api/sms/logs").get_json()["logs"]
    assert any(start_pin in log["reply_sms"] for log in sms_inbox)

    bad_pin = "0000" if start_pin != "0000" else "9999"
    bad_res = captain_client.post(f"/api/requests/{req_id}/verify-pin", json={"pin": bad_pin})
    assert bad_res.status_code == 401
    assert bad_res.get_json()["attempts_remaining"] == 4

    good_res = captain_client.post(f"/api/requests/{req_id}/verify-pin", json={"pin": start_pin})
    assert good_res.status_code == 200
    assert good_res.get_json()["status"] == "IN_PROGRESS"
    assert good_res.get_json()["pin_verified"] is True


def test_start_pin_brute_force_locks_and_alerts_admin(requester_client, captain_client, admin_client):
    res = requester_client.post("/api/requests", json={"raw_text": "Need study help for maths exam"})
    req_id = res.get_json()["request"]["id"]
    captain_client.post(f"/api/requests/{req_id}/accept")

    real_pin = requester_client.get(f"/api/requests/{req_id}").get_json()["request"]["start_pin"]
    wrong_pin = "1111" if real_pin != "1111" else "2222"

    for _ in range(4):
        r = captain_client.post(f"/api/requests/{req_id}/verify-pin", json={"pin": wrong_pin})
        assert r.status_code == 401

    lock_res = captain_client.post(f"/api/requests/{req_id}/verify-pin", json={"pin": wrong_pin})
    assert lock_res.status_code == 423
    assert lock_res.get_json()["locked"] is True

    overview = admin_client.get("/api/admin/overview").get_json()
    categories = [rep["category"] for rep in overview["safety_reports"]]
    assert "PIN_BRUTE_FORCE" in categories


def test_verification_tiers_live_gps_history_and_sos_resolve(requester_client, captain_client):
    tier = SecurityService.compute_verification_tier(
        {
            "id": 3,
            "phone_verified": 1,
            "email_verified": 1,
            "gov_id_verified": 1,
            "selfie_verified": 1,
            "police_verified": 1,
            "safety_gear_checked": 1,
        }
    )
    assert tier["tier"] == "PLATINUM_RESPONDER"

    acc = captain_client.post("/api/requests/2/accept")
    assert acc.status_code == 200
    trip = captain_client.post("/api/requests/2/live-trip", json={"lat": 28.626, "lng": 77.216, "checkin_status": "OK"})
    assert trip.status_code == 200
    assert trip.get_json()["eta_minutes"] >= 1
    assert len(trip.get_json()["gps_history"]) >= 1

    sos = requester_client.post("/api/requests/2/sos", json={"trigger_source": "test_panic"})
    assert sos.status_code == 200
    data = sos.get_json()
    assert data["status"] == "SOS_ESCALATED"
    assert len(data["notified_responders"]) >= 1
    assert any("112" in svc["service"] for svc in data["official_services"])

    resolved = requester_client.post("/api/requests/2/sos/resolve")
    assert resolved.status_code == 200
    assert resolved.get_json()["status"] in ("PIN_PENDING", "IN_PROGRESS")
