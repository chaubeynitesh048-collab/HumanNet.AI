"""End-to-end API workflow tests covering UI, Demo Scenario, Chat, Rating & Captain ID Proof Onboarding."""

from __future__ import annotations


def test_web_ui_no_third_party_branding_and_health_endpoint(client):
    page = client.get("/")
    assert page.status_code == 200
    assert b"HumanNet" in page.data
    assert b"Doorstep 4-Digit Start-Help PIN" in page.data
    assert b"Enable GPS Location Sharing" in page.data
    forbidden = b"rap" + b"ido"
    assert forbidden not in page.data.lower()

    css = client.get("/static/css/style.css")
    assert css.status_code == 200
    assert b"--bg-deep" in css.data

    js = client.get("/static/js/app.js")
    assert js.status_code == 200
    assert b"submitHelpRequest" in js.data
    assert forbidden not in js.data.lower()

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.get_json()["status"] == "ok"


def test_elderly_fall_red_demo_scenario_and_completion(requester_client, captain_client):
    res = requester_client.post(
        "/api/requests",
        json={
            "beneficiary_name": "Kamla Devi (Dadi, 70 yrs)",
            "raw_text": "Ramesh's 70 saal ki dadi ghar par gir gayi hain! Akeeli hain aur turant first-aid help chahiye.",
            "city": "Delhi",
            "female_helper_preferred": True,
            "auto_assign_emergency": True,
        },
    )
    assert res.status_code == 201
    data = res.get_json()
    req = data["request"]
    assert data["risk_assessment"]["risk_tier"] == "RED"
    assert req["status"] == "SOS_ESCALATED"
    assert req["assigned_helper_id"] == 3
    assert len(req["start_pin"]) == 4
    assert data["emergency_alert"]["ok"] is True

    pin_res = captain_client.post(
        f"/api/requests/{req['id']}/verify-pin",
        json={"pin": req["start_pin"]},
    )
    assert pin_res.status_code == 200
    assert pin_res.get_json()["status"] == "IN_PROGRESS"

    safe_chat = requester_client.post(
        f"/api/requests/{req['id']}/messages",
        json={"content": "Gate is open, please come to 2nd floor."},
    )
    assert safe_chat.status_code == 201

    phone_chat = requester_client.post(
        f"/api/requests/{req['id']}/messages",
        json={"content": "Call 9811998877"},
    )
    assert phone_chat.status_code == 201
    assert "9811998877" not in phone_chat.get_json()["display_text"]

    scam_chat = captain_client.post(
        f"/api/requests/{req['id']}/messages",
        json={"content": "Send 1000 advance on GPay and share OTP"},
    )
    assert scam_chat.status_code == 422
    assert scam_chat.get_json()["safety_scan"]["verdict"] == "BLOCKED"

    comp = requester_client.post(
        f"/api/requests/{req['id']}/complete",
        json={"stars": 5, "safety_rating": 5, "thank_you_note": "Saved Dadi quickly!"},
    )
    assert comp.status_code == 200
    assert comp.get_json()["status"] == "COMPLETED"
    assert comp.get_json()["karma_earned"] == 35


def test_unsafe_request_blocked_and_captain_id_proof_onboarding(app, requester_client):
    blocked = requester_client.post(
        "/api/requests",
        json={"raw_text": "Need someone to deliver weapon and fake id"},
    )
    assert blocked.status_code == 400
    assert blocked.get_json()["blocked_by_safety_ai"] is True

    # Send OTP first for new Banaras Captain
    otp_res = requester_client.post("/api/auth/send-mobile-otp", json={"phone": "9811445566"})
    otp_code = otp_res.get_json()["demo_otp"]

    # Invalid Aadhaar (< 12 digits) must be rejected
    bad_id = requester_client.post(
        "/api/helpers/register",
        json={
            "name": "Dr. Neha Kapoor",
            "city": "Banaras",
            "phone": "9811445566",
            "otp_code": otp_code,
            "password": "NewCap@123",
            "gov_id_type": "Aadhaar",
            "gov_id_number": "12345",
            "gov_id_doc_name": "aadhaar_scan.pdf",
            "selfie_verified": True,
        },
    )
    assert bad_id.status_code == 400

    # Valid Aadhaar + OTP + Document + Selfie Liveness succeeds and masks ID number
    reg = requester_client.post(
        "/api/helpers/register",
        json={
            "name": "Dr. Neha Kapoor",
            "city": "Banaras",
            "gender": "female",
            "role": "responder",
            "phone": "9811445566",
            "otp_code": otp_code,
            "password": "NewCap@123",
            "gov_id_type": "Aadhaar",
            "gov_id_number": "451288993344",
            "gov_id_doc_name": "aadhaar_neha.pdf",
            "skills": ["first_aid", "elder_care"],
            "selfie_verified": True,
            "police_verified": True,
        },
    )
    assert reg.status_code == 201
    reg_data = reg.get_json()
    assert reg_data["gov_id_number_masked"] == "XXXX-XXXX-3344"
    assert reg_data["city"] == "Banaras"
    assert reg_data["verification"]["tier"] == "PLATINUM_RESPONDER"

    new_cap = app.test_client()
    login_res = new_cap.post(
        "/api/auth/login",
        json={
            "portal": "captain",
            "humannet_code": reg_data["humannet_code"],
            "phone": "9811445566",
            "password": "NewCap@123",
        },
    )
    assert login_res.status_code == 200
    avail = new_cap.patch(f"/api/helpers/{reg_data['helper_id']}/availability", json={"is_available": False})
    assert avail.status_code == 200
    assert avail.get_json()["is_available"] is False
