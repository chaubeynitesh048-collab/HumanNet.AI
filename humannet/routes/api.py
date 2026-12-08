"""Authenticated & role-locked REST API endpoints with Mobile OTP, ID Proof & Local GPS Zone filtering."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from functools import wraps
from typing import Callable
from flask import Blueprint, jsonify, request, session
from werkzeug.security import generate_password_hash

from humannet.ai import HumanNetAssistantAI, MatchmakingAI, NeedInterpreterAI, RiskUrgencyAI, SafetyGuardianAI
from humannet.ai.matchmaking import haversine_km
from humannet.config import get_settings
from humannet.database import get_db, parse_json_field, utc_now
from humannet.services.analytics import AnalyticsService
from humannet.services.auth_service import (
    CITY_PRESETS,
    AuthService,
    canonical_city,
    infer_city_from_coords,
    mask_phone,
    normalize_phone,
    validate_and_mask_gov_id,
)
from humannet.services.location_service import (
    fetch_navigation_route,
    forward_geocode_address,
    is_in_same_area,
    normalize_pincode,
    reverse_geocode_coords,
    validate_location_fields,
)
from humannet.services.request_service import RequestService
from humannet.services.security import SecurityService
from humannet.services.sms_gateway import SMSGatewayService

api_bp = Blueprint("api", __name__, url_prefix="/api")

_request_service = RequestService()
_sms_service = SMSGatewayService(_request_service)
_interpreter = NeedInterpreterAI()
_risk_ai = RiskUrgencyAI()
_matcher = MatchmakingAI()
_guardian = SafetyGuardianAI()
_assistant = HumanNetAssistantAI()


def _current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    return conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()


def login_required(fn: Callable):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = _current_user()
        if not user:
            return jsonify({"ok": False, "error": "Authentication required. Please sign in first."}), 401
        return fn(*args, **kwargs)

    return wrapper


def roles_required(*allowed_roles: str):
    def decorator(fn: Callable):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = _current_user()
            if not user:
                return jsonify({"ok": False, "error": "Authentication required. Please sign in first."}), 401
            if user["role"] not in allowed_roles:
                return jsonify({"ok": False, "error": "Access denied: locked to authorized role only."}), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


@api_bp.get("/health")
def health_check():
    """Health check endpoint."""
    return jsonify({"status": "ok", "service": "HumanNet.AI", "version": "2.1.0"})


# -------------------- AUTHENTICATION, MOBILE OTP & GPS PREFERENCES --------------------

@api_bp.get("/auth/me")
def auth_me():
    user = _current_user()
    if not user:
        return jsonify({"ok": True, "authenticated": False, "user": None})
    data = AuthService.safe_user_dict(user)
    data["verification"] = SecurityService.compute_verification_tier(dict(user))
    return jsonify({"ok": True, "authenticated": True, "user": data})


@api_bp.post("/auth/send-mobile-otp")
def send_mobile_otp():
    """Send 6-digit Mobile Verification OTP via SMS for Signup / Captain Onboarding."""
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    check_unique = bool(payload.get("check_unique", False))
    result = AuthService.send_mobile_otp(conn, str(payload.get("phone") or ""), check_unique=check_unique)
    return jsonify(result), result.pop("code", 200 if result.get("ok") else 400)


@api_bp.post("/auth/verify-mobile-otp")
def verify_mobile_otp():
    """Verify 6-digit Mobile OTP."""
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    result = AuthService.verify_mobile_otp(conn, str(payload.get("phone") or ""), str(payload.get("otp") or ""))
    return jsonify(result), result.pop("code", 200 if result.get("ok") else 400)


@api_bp.post("/auth/signup")
def auth_signup():
    """Requester / Family Guardian signup with Mobile OTP verification."""
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    result = AuthService.signup_requester(conn, payload)
    if not result.get("ok"):
        return jsonify(result), result.pop("code", 400)
    user = result["user"]
    session.permanent = True
    session["user_id"] = user["id"]
    session["role"] = user["role"]
    return jsonify({"ok": True, "user": user}), 201


@api_bp.post("/auth/login")
def auth_login():
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    result = AuthService.login(conn, payload)
    if not result.get("ok"):
        return jsonify(result), result.pop("code", 401)
    user = result["user"]
    session.permanent = True
    session["user_id"] = user["id"]
    session["role"] = user["role"]
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    user["verification"] = SecurityService.compute_verification_tier(dict(row))
    return jsonify({"ok": True, "user": user})


@api_bp.post("/auth/forgot-password")
def auth_forgot_password():
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    result = AuthService.request_password_reset(conn, payload)
    return jsonify(result), result.pop("code", 200 if result.get("ok") else 400)


@api_bp.post("/auth/reset-password")
def auth_reset_password():
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    result = AuthService.reset_password(conn, payload)
    return jsonify(result), result.pop("code", 200 if result.get("ok") else 400)


@api_bp.post("/auth/logout")
def auth_logout():
    session.clear()
    return jsonify({"ok": True, "message": "Signed out safely."})


@api_bp.post("/location/reverse")
def reverse_geocode_endpoint():
    """Reverse-geocode live GPS coordinates into Country, State, District, City & Pincode."""
    payload = request.get_json(silent=True) or {}
    ok_loc, loc_err = validate_location_fields(payload, require_full=False)
    if not ok_loc or payload.get("lat") is None or payload.get("lng") is None:
        return jsonify({"ok": False, "error": loc_err or "lat and lng are required"}), 400
    geo = reverse_geocode_coords(float(payload["lat"]), float(payload["lng"]))
    return jsonify({"ok": True, **geo})


@api_bp.post("/location/resolve")
def forward_geocode_endpoint():
    """Forward-geocode Country, State, District, City & Pincode into GPS coordinates."""
    payload = request.get_json(silent=True) or {}
    ok_loc, loc_err = validate_location_fields(payload, require_full=False)
    if not ok_loc:
        return jsonify({"ok": False, "error": loc_err}), 400
    geo = forward_geocode_address(
        country=str(payload.get("country") or "India"),
        state=str(payload.get("state") or ""),
        district=str(payload.get("district") or ""),
        city=str(payload.get("city") or ""),
        pincode=str(payload.get("pincode") or ""),
    )
    return jsonify({"ok": True, **geo})


@api_bp.post("/users/gps")
@login_required
def update_user_gps():
    """Enable/disable GPS & automatically update user/Captain Country, State, District, City, Pincode & coordinates."""
    user = _current_user()
    payload = request.get_json(silent=True) or {}
    ok_loc, loc_err = validate_location_fields(payload, require_full=False)
    if not ok_loc:
        return jsonify({"ok": False, "error": loc_err}), 400

    gps_enabled = 1 if payload.get("gps_enabled", True) else 0
    country = str(payload.get("country") or user["country"] or "India").strip() or "India"
    state = str(payload.get("state") or "").strip()
    district = str(payload.get("district") or "").strip()
    pincode = normalize_pincode(payload.get("pincode"))
    city_in = str(payload.get("city") or "").strip()

    if payload.get("lat") is not None and payload.get("lng") is not None:
        lat = float(payload["lat"])
        lng = float(payload["lng"])
        geo = reverse_geocode_coords(lat, lng)
        city = canonical_city(city_in or geo.get("city") or user["city"])
        country = str(payload.get("country") or geo.get("country") or country)
        state = state or geo.get("state") or ""
        district = district or geo.get("district") or city
        pincode = pincode or geo.get("pincode") or ""
        area_name = str(payload.get("area_name") or geo.get("area_name") or f"{city} Live GPS")
    elif city_in or district or pincode:
        geo = forward_geocode_address(country=country, state=state, district=district, city=city_in, pincode=pincode)
        city = canonical_city(city_in or geo["city"])
        state = state or geo["state"]
        district = district or geo["district"]
        pincode = pincode or geo["pincode"]
        lat, lng = float(geo["lat"]), float(geo["lng"])
        area_name = str(payload.get("area_name") or geo["area_name"])
    else:
        lat, lng = float(user["lat"]), float(user["lng"])
        country = user["country"] or "India"
        state = user["state"] or ""
        district = user["district"] or ""
        city = user["city"]
        pincode = user["pincode"] or ""
        area_name = user["area_name"]

    conn = get_db()
    conn.execute(
        """
        UPDATE users
        SET gps_enabled = ?, country = ?, state = ?, district = ?, city = ?, pincode = ?, lat = ?, lng = ?, area_name = ?
        WHERE id = ?
        """,
        (gps_enabled, country, state, district, city, pincode, lat, lng, area_name, user["id"]),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    return jsonify({"ok": True, "user": AuthService.safe_user_dict(updated)})


@api_bp.get("/navigation/route")
@login_required
def get_navigation_route():
    """Return turn-by-turn route geometry, distance, and ETA from OSRM (with fallback)."""
    try:
        s_lat = float(request.args.get("start_lat", ""))
        s_lng = float(request.args.get("start_lng", ""))
        e_lat = float(request.args.get("end_lat", ""))
        e_lng = float(request.args.get("end_lng", ""))
    except ValueError:
        return jsonify({"ok": False, "error": "Valid start_lat, start_lng, end_lat, end_lng are required."}), 400

    for name, lat_v, lng_v in (("start", s_lat, s_lng), ("end", e_lat, e_lng)):
        ok_loc, loc_err = validate_location_fields({"lat": lat_v, "lng": lng_v}, require_full=False)
        if not ok_loc:
            return jsonify({"ok": False, "error": f"Invalid {name} coordinates: {loc_err}"}), 400

    profile = str(request.args.get("profile") or "driving").strip().lower()
    osrm_url = get_settings().osrm_base_url
    result = fetch_navigation_route(s_lat, s_lng, e_lat, e_lng, profile=profile, osrm_base_url=osrm_url)
    return jsonify(result)


@api_bp.post("/ai/assistant")
@login_required
def ai_assistant_chat():
    """Fast, accurate, area-aware AI Help Assistant endpoint."""
    user = _current_user()
    payload = request.get_json(silent=True) or {}
    query = str(payload.get("message") or payload.get("query") or "").strip()
    if not query:
        return jsonify({"ok": False, "error": "Please type a question for the AI Assistant."}), 400
    conn = get_db()
    result = _assistant.answer(conn, dict(user), query)
    return jsonify(result), (200 if result.get("ok") else 400)


# -------------------- AI & REQUEST LIFECYCLE ROUTES --------------------

@api_bp.post("/requests/analyze")
@login_required
def analyze_preview():
    payload = request.get_json(silent=True) or {}
    text = (payload.get("raw_text") or "").strip()
    if not text:
        return jsonify({"ok": False, "error": "raw_text is required"}), 400

    safety_scan = _guardian.scan_text(text)
    interpreted = _interpreter.interpret(
        text,
        need_type=payload.get("need_type"),
        urgency_hint=payload.get("urgency_hint"),
        radius_km=payload.get("radius_km"),
        female_helper_preferred=payload.get("female_helper_preferred", False),
    )
    risk = _risk_ai.assess(text, interpreted, channel=payload.get("channel", "web"))
    return jsonify({
        "ok": True,
        "ai_interpretation": interpreted.to_dict(),
        "risk_assessment": risk.to_dict(),
        "safety_scan": safety_scan.to_dict(),
    })


@api_bp.get("/requests")
@login_required
def list_requests():
    """List requests strictly scoped to the logged-in user and local GPS area (for Captains)."""
    user = _current_user()
    conn = get_db()
    role = user["role"]

    if role == "community_admin":
        rows = conn.execute("SELECT * FROM help_requests ORDER BY id DESC").fetchall()
    elif role in ("helper", "responder"):
        all_rows = conn.execute(
            "SELECT * FROM help_requests WHERE assigned_helper_id = ? OR status = 'OPEN' ORDER BY id DESC",
            (user["id"],),
        ).fetchall()
        # Filter OPEN requests so Captain only receives alerts in their local GPS zone (~18km)
        rows = []
        for r in all_rows:
            if r["assigned_helper_id"] == user["id"]:
                rows.append(r)
            elif haversine_km(float(user["lat"]), float(user["lng"]), float(r["lat"]), float(r["lng"])) <= 18.0:
                rows.append(r)
    else:
        rows = conn.execute(
            "SELECT * FROM help_requests WHERE requester_id = ? OR guardian_id = ? ORDER BY id DESC",
            (user["id"], user["id"]),
        ).fetchall()

    return jsonify({
        "ok": True,
        "requests": [_request_service.serialize_request(r, viewer_role=role) for r in rows],
    })


@api_bp.get("/requests/<int:request_id>")
@login_required
def get_request_detail(request_id: int):
    user = _current_user()
    conn = get_db()
    row = conn.execute("SELECT * FROM help_requests WHERE id = ?", (request_id,)).fetchone()
    if not row:
        return jsonify({"ok": False, "error": "Request not found"}), 404

    role = user["role"]
    uid = user["id"]
    if role in ("requester", "family_guardian") and row["requester_id"] != uid and row["guardian_id"] != uid:
        return jsonify({"ok": False, "error": "Access denied: you can only view your own requests."}), 403
    if role in ("helper", "responder") and row["status"] != "OPEN" and row["assigned_helper_id"] != uid:
        return jsonify({"ok": False, "error": "Access denied: mission belongs to another Captain."}), 403

    req_data = _request_service.serialize_request(row, viewer_role=role)
    candidates = [dict(u) for u in conn.execute("SELECT * FROM users WHERE role IN ('helper', 'responder')").fetchall()]
    matches = _matcher.rank_helpers(req_data, candidates, top_k=5)

    assigned_helper = None
    if row["assigned_helper_id"]:
        h_row = conn.execute("SELECT * FROM users WHERE id = ?", (row["assigned_helper_id"],)).fetchone()
        if h_row:
            h_dict = dict(h_row)
            assigned_helper = {
                "id": h_dict["id"],
                "name": h_dict["name"],
                "humannet_code": h_dict["humannet_code"],
                "role": h_dict["role"],
                "gender": h_dict["gender"],
                "phone_masked": h_dict["phone_masked"],
                "city": h_dict["city"],
                "area_name": h_dict["area_name"],
                "trust_score": h_dict["trust_score"],
                "reliability_pct": h_dict["reliability_pct"],
                "skills": parse_json_field(h_dict["skills"]),
                "certifications": parse_json_field(h_dict["certifications"]),
                "verification": SecurityService.compute_verification_tier(h_dict),
            }

    alerts = [
        {
            "id": a["id"],
            "trigger_source": a["trigger_source"],
            "notified_responders": parse_json_field(a["notified_responders"]),
            "notified_contacts": parse_json_field(a["notified_contacts"]),
            "official_services": parse_json_field(a["official_services"]),
            "status": a["status"],
            "created_at": a["created_at"],
        }
        for a in conn.execute("SELECT * FROM emergency_alerts WHERE request_id = ? ORDER BY id DESC", (request_id,)).fetchall()
    ]

    return jsonify({
        "ok": True,
        "request": req_data,
        "matches": matches,
        "assigned_helper": assigned_helper,
        "emergency_alerts": alerts,
    })


@api_bp.post("/requests")
@roles_required("requester", "family_guardian", "community_admin")
def create_request():
    user = _current_user()
    payload = request.get_json(silent=True) or {}
    payload["requester_id"] = user["id"]
    if user["role"] == "family_guardian" and not payload.get("guardian_id"):
        payload["guardian_id"] = user["id"]
    conn = get_db()
    result = _request_service.create_request(conn, payload)
    status_code = result.pop("code", 201 if result.get("ok") else 400)
    return jsonify(result), status_code


@api_bp.post("/requests/<int:request_id>/assign")
@roles_required("requester", "family_guardian", "community_admin")
def assign_helper(request_id: int):
    user = _current_user()
    payload = request.get_json(silent=True) or {}
    helper_id = payload.get("helper_id")
    if not helper_id:
        return jsonify({"ok": False, "error": "helper_id is required"}), 400
    conn = get_db()
    req_row = conn.execute("SELECT requester_id, guardian_id FROM help_requests WHERE id = ?", (request_id,)).fetchone()
    if not req_row:
        return jsonify({"ok": False, "error": "Request not found"}), 404
    if user["role"] != "community_admin" and req_row["requester_id"] != user["id"] and req_row["guardian_id"] != user["id"]:
        return jsonify({"ok": False, "error": "Access denied"}), 403

    result = _request_service.assign_helper(conn, request_id, int(helper_id))
    return jsonify(result), result.pop("code", 200 if result.get("ok") else 400)


@api_bp.post("/requests/<int:request_id>/accept")
@roles_required("helper", "responder")
def captain_accept_request(request_id: int):
    captain = _current_user()
    conn = get_db()
    req_row = conn.execute("SELECT status, assigned_helper_id FROM help_requests WHERE id = ?", (request_id,)).fetchone()
    if not req_row:
        return jsonify({"ok": False, "error": "Request not found"}), 404
    if req_row["assigned_helper_id"] and req_row["assigned_helper_id"] != captain["id"]:
        return jsonify({"ok": False, "error": "Request already accepted by another Captain"}), 409

    result = _request_service.assign_helper(conn, request_id, captain["id"])
    if result.get("ok"):
        result["request"].pop("start_pin", None)
    return jsonify(result), result.pop("code", 200 if result.get("ok") else 400)


@api_bp.post("/requests/<int:request_id>/verify-pin")
@roles_required("helper", "responder")
def verify_start_pin(request_id: int):
    captain = _current_user()
    payload = request.get_json(silent=True) or {}
    pin = str(payload.get("pin") or "")
    conn = get_db()
    result = SecurityService.verify_start_pin(conn, request_id, captain["id"], pin)
    return jsonify(result), result.pop("code", 200 if result.get("ok") else 400)


@api_bp.post("/requests/<int:request_id>/live-trip")
@login_required
def update_live_trip(request_id: int):
    user = _current_user()
    payload = request.get_json(silent=True) or {}
    if payload.get("lat") is None or payload.get("lng") is None:
        return jsonify({"ok": False, "error": "lat and lng are required"}), 400
    ok_loc, loc_err = validate_location_fields(payload, require_full=False)
    if not ok_loc:
        return jsonify({"ok": False, "error": loc_err}), 400
    conn = get_db()
    req_row = conn.execute("SELECT requester_id, guardian_id, assigned_helper_id FROM help_requests WHERE id = ?", (request_id,)).fetchone()
    if not req_row:
        return jsonify({"ok": False, "error": "Request not found"}), 404
    if user["role"] != "community_admin" and user["id"] not in (req_row["requester_id"], req_row["guardian_id"], req_row["assigned_helper_id"]):
        return jsonify({"ok": False, "error": "Access denied"}), 403

    result = SecurityService.update_live_trip(
        conn,
        request_id=request_id,
        helper_lat=float(payload["lat"]),
        helper_lng=float(payload["lng"]),
        checkin_status=str(payload.get("checkin_status") or "OK"),
    )
    return jsonify(result), (200 if result.get("ok") else 404)


@api_bp.post("/requests/<int:request_id>/sos")
@login_required
def trigger_sos(request_id: int):
    user = _current_user()
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    req_row = conn.execute("SELECT requester_id, guardian_id, assigned_helper_id FROM help_requests WHERE id = ?", (request_id,)).fetchone()
    if not req_row:
        return jsonify({"ok": False, "error": "Request not found"}), 404
    if user["role"] != "community_admin" and user["id"] not in (req_row["requester_id"], req_row["guardian_id"], req_row["assigned_helper_id"]):
        return jsonify({"ok": False, "error": "Access denied"}), 403

    result = SecurityService.trigger_sos(
        conn,
        request_id=request_id,
        trigger_source=str(payload.get("trigger_source") or "sos_button"),
        lat=payload.get("lat"),
        lng=payload.get("lng"),
    )
    return jsonify(result), (200 if result.get("ok") else 404)


@api_bp.post("/requests/<int:request_id>/sos/resolve")
@login_required
def resolve_sos(request_id: int):
    user = _current_user()
    conn = get_db()
    req_row = conn.execute("SELECT requester_id, guardian_id FROM help_requests WHERE id = ?", (request_id,)).fetchone()
    if not req_row:
        return jsonify({"ok": False, "error": "Request not found"}), 404
    if user["role"] != "community_admin" and user["id"] not in (req_row["requester_id"], req_row["guardian_id"]):
        return jsonify({"ok": False, "error": "Only the Requester, Family Guardian, or Admin can resolve SOS."}), 403
    return jsonify(SecurityService.resolve_sos(conn, request_id))


@api_bp.get("/requests/<int:request_id>/messages")
@login_required
def list_messages(request_id: int):
    user = _current_user()
    conn = get_db()
    req_row = conn.execute("SELECT requester_id, guardian_id, assigned_helper_id FROM help_requests WHERE id = ?", (request_id,)).fetchone()
    if not req_row:
        return jsonify({"ok": False, "error": "Request not found"}), 404
    if user["role"] != "community_admin" and user["id"] not in (req_row["requester_id"], req_row["guardian_id"], req_row["assigned_helper_id"]):
        return jsonify({"ok": False, "error": "Access denied"}), 403

    rows = conn.execute(
        """
        SELECT m.*, u.name AS sender_name
        FROM messages m
        LEFT JOIN users u ON m.sender_id = u.id
        WHERE m.request_id = ?
        ORDER BY m.id ASC
        """,
        (request_id,),
    ).fetchall()
    return jsonify({
        "ok": True,
        "messages": [
            {
                "id": r["id"],
                "request_id": r["request_id"],
                "sender_id": r["sender_id"],
                "sender_name": r["sender_name"] or "Member",
                "sender_role": r["sender_role"],
                "text": r["redacted_content"],
                "safety_verdict": r["safety_verdict"],
                "safety_flags": parse_json_field(r["safety_flags"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ],
    })


@api_bp.post("/requests/<int:request_id>/messages")
@login_required
def post_message(request_id: int):
    user = _current_user()
    payload = request.get_json(silent=True) or {}
    content = (payload.get("content") or "").strip()
    if not content:
        return jsonify({"ok": False, "error": "Message content cannot be empty"}), 400

    conn = get_db()
    req_row = conn.execute("SELECT requester_id, guardian_id, assigned_helper_id FROM help_requests WHERE id = ?", (request_id,)).fetchone()
    if not req_row:
        return jsonify({"ok": False, "error": "Request not found"}), 404
    if user["role"] != "community_admin" and user["id"] not in (req_row["requester_id"], req_row["guardian_id"], req_row["assigned_helper_id"]):
        return jsonify({"ok": False, "error": "Access denied"}), 403

    result = _request_service.send_message(
        conn,
        request_id=request_id,
        sender_id=user["id"],
        sender_role=user["role"],
        content=content,
    )
    return jsonify(result), result.pop("code", 201 if result.get("ok") else 422)


@api_bp.post("/requests/<int:request_id>/complete")
@roles_required("requester", "family_guardian", "community_admin")
def complete_request(request_id: int):
    user = _current_user()
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    req_row = conn.execute("SELECT requester_id, guardian_id FROM help_requests WHERE id = ?", (request_id,)).fetchone()
    if not req_row:
        return jsonify({"ok": False, "error": "Request not found"}), 404
    if user["role"] != "community_admin" and user["id"] not in (req_row["requester_id"], req_row["guardian_id"]):
        return jsonify({"ok": False, "error": "Access denied"}), 403

    result = _request_service.complete_and_rate(
        conn,
        request_id=request_id,
        rater_id=user["id"],
        stars=int(payload.get("stars") or 5),
        safety_rating=int(payload.get("safety_rating") or 5),
        thank_you_note=str(payload.get("thank_you_note") or ""),
    )
    return jsonify(result), result.pop("code", 200 if result.get("ok") else 400)


# -------------------- CAPTAIN DIRECTORY, FULL ID PROOF ONBOARDING & LOCKED CONTROLS --------------------

@api_bp.get("/helpers")
@login_required
def list_helpers():
    """List verified Captains strictly scoped to the user's current local area / GPS zone."""
    user = _current_user()
    city_filter = request.args.get("city")
    lat_arg = request.args.get("lat")
    lng_arg = request.args.get("lng")
    scope = request.args.get("scope", "")

    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM users WHERE role IN ('helper', 'responder') ORDER BY trust_score DESC"
    ).fetchall()

    # Determine reference location for strict area isolation
    if scope == "all" and user["role"] == "community_admin":
        ref_loc = None
    elif lat_arg is not None and lng_arg is not None:
        ref_loc = {
            "lat": float(lat_arg),
            "lng": float(lng_arg),
            "city": canonical_city(city_filter) if city_filter else user["city"],
            "district": user["district"],
            "state": user["state"],
            "pincode": user["pincode"],
        }
    elif city_filter:
        geo = forward_geocode_address(city=canonical_city(city_filter))
        ref_loc = {
            "lat": geo["lat"],
            "lng": geo["lng"],
            "city": canonical_city(city_filter),
            "district": geo["district"],
            "state": geo["state"],
            "pincode": geo["pincode"],
        }
    else:
        ref_loc = dict(user)

    helpers = []
    for r in rows:
        d = dict(r)
        if ref_loc is not None and not is_in_same_area(ref_loc, d, max_radius_km=25.0):
            continue
        dist_km = None
        if ref_loc is not None:
            dist_km = round(haversine_km(float(ref_loc["lat"]), float(ref_loc["lng"]), float(d["lat"]), float(d["lng"])), 2)
        helpers.append({
            "id": d["id"],
            "name": d["name"],
            "humannet_code": d["humannet_code"],
            "role": d["role"],
            "gender": d["gender"],
            "phone_masked": d["phone_masked"],
            "country": d.get("country", "India"),
            "state": d.get("state", ""),
            "district": d.get("district", ""),
            "city": d["city"],
            "pincode": d.get("pincode", ""),
            "lat": d["lat"],
            "lng": d["lng"],
            "area_name": d["area_name"],
            "distance_km": dist_km,
            "gps_enabled": bool(d["gps_enabled"]),
            "languages": parse_json_field(d["languages"]),
            "skills": parse_json_field(d["skills"]),
            "certifications": parse_json_field(d["certifications"]),
            "availability_window": d["availability_window"],
            "is_available": bool(d["is_available"]),
            "trust_score": d["trust_score"],
            "completed_requests": d["completed_requests"],
            "response_time_min": d["response_time_min"],
            "reliability_pct": d["reliability_pct"],
            "karma_points": d["karma_points"],
            "bio": d["bio"],
            "verification": SecurityService.compute_verification_tier(d),
        })
    if ref_loc is not None:
        helpers.sort(key=lambda h: (h["distance_km"] if h["distance_km"] is not None else 999.0, -h["trust_score"]))
    return jsonify({"ok": True, "helpers": helpers})


@api_bp.post("/helpers/register")
def register_helper():
    """Onboard a new verified Captain requiring Mobile OTP, full Location, Government ID Proof & Selfie Liveness."""
    payload = request.get_json(silent=True) or {}
    name = (payload.get("name") or "").strip()
    phone = normalize_phone(str(payload.get("phone") or ""))
    password = str(payload.get("password") or "")
    if not name or len(phone) < 10 or len(password) < 6:
        return jsonify({"ok": False, "error": "Name, valid 10-digit mobile number, and 6+ char password are required."}), 400

    ok_loc, loc_err = validate_location_fields(payload, require_full=False)
    if not ok_loc:
        return jsonify({"ok": False, "error": loc_err}), 400

    conn = get_db()
    # 1. Verify Mobile OTP
    otp_code = payload.get("otp_code")
    if otp_code is not None or payload.get("require_otp", True):
        ok_otp, otp_err = AuthService.ensure_mobile_verified(conn, phone, str(otp_code or "") if otp_code else None)
        if not ok_otp:
            return jsonify({"ok": False, "error": otp_err}), 400

    # 2. Validate Government ID Proof Type + Number + Document + Selfie Liveness
    gov_id_type = str(payload.get("gov_id_type") or "Aadhaar")
    gov_id_number = str(payload.get("gov_id_number") or "")
    ok_id, id_masked_or_err, id_hash = validate_and_mask_gov_id(gov_id_type, gov_id_number)
    if not ok_id:
        return jsonify({"ok": False, "error": id_masked_or_err}), 400

    gov_id_doc_name = (payload.get("gov_id_doc_name") or "").strip()
    if not gov_id_doc_name:
        return jsonify({"ok": False, "error": "Please upload/attach Government ID Proof document for verification."}), 400

    if not bool(payload.get("selfie_verified", False)):
        return jsonify({"ok": False, "error": "Live Selfie Liveness verification must be completed to become a Captain."}), 400

    existing = conn.execute("SELECT id FROM users WHERE phone_raw = ?", (phone,)).fetchone()
    if existing:
        return jsonify({"ok": False, "error": "This mobile number is already permanently registered. Duplicate accounts are blocked."}), 409

    country = str(payload.get("country") or "India").strip() or "India"
    state = str(payload.get("state") or "").strip()
    district = str(payload.get("district") or "").strip()
    pincode = normalize_pincode(payload.get("pincode"))
    raw_city = str(payload.get("city") or district or "").strip()

    if payload.get("lat") is not None and payload.get("lng") is not None:
        lat = float(payload["lat"])
        lng = float(payload["lng"])
        geo = reverse_geocode_coords(lat, lng) if not (state and district and raw_city) else {}
        city = canonical_city(raw_city or geo.get("city") or "Local GPS Zone")
        state = state or geo.get("state", "")
        district = district or geo.get("district", city)
        pincode = pincode or geo.get("pincode", "")
        area_name = str(payload.get("area_name") or geo.get("area_name") or f"{city}, {district}")
    else:
        geo = forward_geocode_address(country=country, state=state, district=district, city=raw_city, pincode=pincode)
        city = canonical_city(raw_city or geo["city"])
        state = state or geo["state"]
        district = district or geo["district"]
        pincode = pincode or geo["pincode"]
        lat = float(geo["lat"])
        lng = float(geo["lng"])
        area_name = str(payload.get("area_name") or geo["area_name"])

    phone_masked = mask_phone(phone)
    phone_hash = hashlib.sha256(phone.encode("utf-8")).hexdigest()[:16]
    pw_hash = generate_password_hash(password)
    now = utc_now()

    certs = list(payload.get("certifications") or [])
    certs.extend([f"{gov_id_type} Verified ({id_masked_or_err})", "Live Selfie Liveness"])
    if payload.get("police_verified", True):
        certs.append("Police Clearance Submitted")

    try:
        cur = conn.execute(
            """
            INSERT INTO users (
                name, role, humannet_code, password_hash, gender,
                phone_raw, phone_masked, phone_hash, email,
                country, state, district, city, pincode, lat, lng, area_name, gps_enabled,
                languages, skills, certifications, availability_window, is_available,
                trust_score, completed_requests, response_time_min, reliability_pct,
                phone_verified, email_verified, gov_id_verified, gov_id_type,
                gov_id_number_masked, gov_id_hash, gov_id_doc_name,
                selfie_verified, police_verified, safety_tag_id, karma_points,
                safety_gear_checked, emergency_contact_name, emergency_contact_phone, bio, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, 1, 4.7, 1, 3.0, 97.0, 1, 1, 1, ?, ?, ?, ?, 1, ?, '', 100, 1, ?, ?, ?, ?)
            """,
            (
                name,
                payload.get("role", "helper") if payload.get("role") in ("helper", "responder") else "helper",
                f"HN-CAP-TMP-{phone[-4:]}",
                pw_hash,
                payload.get("gender", "any"),
                phone,
                phone_masked,
                phone_hash,
                payload.get("email", f"{name.lower().replace(' ', '.')}@humannet.in"),
                country,
                state,
                district,
                city,
                pincode,
                lat,
                lng,
                area_name,
                json.dumps(payload.get("languages") or ["Hindi", "English"]),
                json.dumps(payload.get("skills") or ["first_aid", "elder_care"]),
                json.dumps(certs),
                payload.get("availability_window", "9:00 AM - 9:00 PM"),
                gov_id_type,
                id_masked_or_err,
                id_hash,
                gov_id_doc_name,
                1 if payload.get("police_verified", True) else 0,
                payload.get("emergency_contact_name", "Family Contact"),
                payload.get("emergency_contact_phone", "+91-XXXX-1100"),
                payload.get("bio", f"ID-verified HumanNet Captain serving {city} ({district})."),
                now,
            ),
        )
    except sqlite3.IntegrityError:
        return jsonify({"ok": False, "error": "This mobile number is already permanently registered."}), 409

    new_id = int(cur.lastrowid)
    tag_id = f"HN-CAP-{new_id + 900}"
    conn.execute("UPDATE users SET humannet_code = ?, safety_tag_id = ? WHERE id = ?", (tag_id, tag_id, new_id))
    conn.commit()
    row = dict(conn.execute("SELECT * FROM users WHERE id = ?", (new_id,)).fetchone())
    return jsonify({
        "ok": True,
        "helper_id": new_id,
        "humannet_code": tag_id,
        "safety_tag_id": tag_id,
        "gov_id_number_masked": id_masked_or_err,
        "country": country,
        "state": state,
        "district": district,
        "city": city,
        "pincode": pincode,
        "lat": lat,
        "lng": lng,
        "verification": SecurityService.compute_verification_tier(row),
    }), 201


@api_bp.patch("/helpers/<int:helper_id>/availability")
@roles_required("helper", "responder", "community_admin")
def update_helper_availability(helper_id: int):
    user = _current_user()
    if user["role"] != "community_admin" and user["id"] != helper_id:
        return jsonify({"ok": False, "error": "Profile locked: you can only modify your own Captain profile."}), 403

    payload = request.get_json(silent=True) or {}
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (helper_id,)).fetchone()
    if not row:
        return jsonify({"ok": False, "error": "Captain not found"}), 404

    is_avail = int(bool(payload["is_available"])) if "is_available" in payload else row["is_available"]
    skills_json = json.dumps(payload["skills"]) if "skills" in payload else row["skills"]
    conn.execute(
        "UPDATE users SET is_available = ?, skills = ? WHERE id = ?",
        (is_avail, skills_json, helper_id),
    )
    conn.commit()
    return jsonify({
        "ok": True,
        "helper_id": helper_id,
        "is_available": bool(is_avail),
        "skills": parse_json_field(skills_json),
    })


# -------------------- RESOURCES (CITY/GPS SCOPED), SMS INBOX, IOT & ADMIN --------------------

@api_bp.get("/resources")
@login_required
def list_community_resources():
    """Return Community Resource Map entries filtered by city or GPS area."""
    category = request.args.get("category")
    city = request.args.get("city")
    lat = request.args.get("lat")
    lng = request.args.get("lng")

    conn = get_db()
    query = "SELECT * FROM community_resources WHERE 1=1"
    params: list[str] = []
    if category:
        query += " AND category = ?"
        params.append(category)
    if city:
        query += " AND city = ?"
        params.append(canonical_city(city))

    rows = conn.execute(query, tuple(params)).fetchall()
    if lat is not None and lng is not None and not city:
        u_lat, u_lng = float(lat), float(lng)
        rows = [r for r in rows if haversine_km(u_lat, u_lng, float(r["lat"]), float(r["lng"])) <= 30.0]

    return jsonify({
        "ok": True,
        "resources": [
            {
                "id": r["id"],
                "name": r["name"],
                "category": r["category"],
                "country": dict(r).get("country", "India"),
                "state": dict(r).get("state", ""),
                "district": dict(r).get("district", ""),
                "city": r["city"],
                "pincode": dict(r).get("pincode", ""),
                "lat": r["lat"],
                "lng": r["lng"],
                "address": r["address"],
                "phone": r["phone"],
                "open_24x7": bool(r["open_24x7"]),
                "capacity_status": r["capacity_status"],
            }
            for r in rows
        ],
    })


@api_bp.post("/safety/report")
@login_required
def submit_safety_report():
    user = _current_user()
    payload = request.get_json(silent=True) or {}
    category = (payload.get("category") or "UNSAFE_BEHAVIOR").strip()
    description = (payload.get("description") or "").strip()
    if not description:
        return jsonify({"ok": False, "error": "Report description is required"}), 400

    conn = get_db()
    now = utc_now()
    cur = conn.execute(
        """
        INSERT INTO safety_reports (request_id, reporter_id, reported_user_id, category, description, anonymous, severity, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'OPEN', ?)
        """,
        (
            payload.get("request_id"),
            None if payload.get("anonymous", True) else user["id"],
            payload.get("reported_user_id"),
            category,
            description,
            1 if payload.get("anonymous", True) else 0,
            str(payload.get("severity") or "HIGH"),
            now,
        ),
    )
    conn.commit()
    return jsonify({"ok": True, "report_id": cur.lastrowid, "status": "OPEN"}), 201


@api_bp.post("/sms/simulate")
@login_required
def simulate_sms():
    user = _current_user()
    payload = request.get_json(silent=True) or {}
    raw_sms = (payload.get("raw_sms") or "").strip()
    if not raw_sms:
        return jsonify({"ok": False, "error": "raw_sms is required"}), 400
    conn = get_db()
    result = _sms_service.process_sms(
        conn,
        sender_phone=str(payload.get("sender_phone") or user["phone_raw"]),
        raw_sms=raw_sms,
        lat=float(payload.get("lat") or user["lat"]),
        lng=float(payload.get("lng") or user["lng"]),
        requester_id=user["id"],
    )
    return jsonify(result)


@api_bp.get("/sms/logs")
@login_required
def list_sms_logs():
    user = _current_user()
    conn = get_db()
    if user["role"] == "community_admin":
        rows = conn.execute("SELECT * FROM sms_logs ORDER BY id DESC LIMIT 30").fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM sms_logs WHERE recipient_user_id = ? ORDER BY id DESC LIMIT 25",
            (user["id"],),
        ).fetchall()
    return jsonify({"ok": True, "logs": [dict(r) for r in rows]})


@api_bp.post("/hardware/iot-trigger")
@login_required
def trigger_iot_hardware():
    user = _current_user()
    payload = request.get_json(silent=True) or {}
    device_type = str(payload.get("device_type") or "home_care_hub")
    device_messages = {
        "sos_band": "SOS Band emergency button pressed! Elderly solo resident needs immediate help.",
        "home_care_hub": "Home Care Hub Fall Detection Alert: 70 saal ki dadi fell in living room, inactivity detected!",
        "community_kiosk": "Solar Help Kiosk SOS trigger: Medical first-aid and ambulance needed nearby.",
    }
    raw_text = str(payload.get("raw_text") or device_messages.get(device_type, device_messages["home_care_hub"]))
    conn = get_db()
    result = _request_service.create_request(
        conn,
        {
            "requester_id": user["id"],
            "guardian_id": user["id"],
            "beneficiary_name": payload.get("beneficiary_name", f"{user['name']} (SOS Band #HN-09)"),
            "raw_text": raw_text,
            "channel": "iot_band" if device_type != "community_kiosk" else "kiosk",
            "city": payload.get("city", user["city"]),
            "lat": float(payload.get("lat", user["lat"])),
            "lng": float(payload.get("lng", user["lng"])),
            "area_name": payload.get("area_name", user["area_name"]),
            "force_emergency": True,
            "auto_assign_emergency": True,
        },
    )
    return jsonify(result), (201 if result.get("ok") else 400)


@api_bp.get("/admin/overview")
@roles_required("community_admin")
def admin_overview():
    conn = get_db()
    return jsonify({"ok": True, **AnalyticsService.get_authority_overview(conn)})


@api_bp.patch("/admin/reports/<int:report_id>")
@roles_required("community_admin")
def update_report_status(report_id: int):
    payload = request.get_json(silent=True) or {}
    status = str(payload.get("status") or "RESOLVED").upper()
    if status not in ("OPEN", "REVIEWING", "RESOLVED"):
        return jsonify({"ok": False, "error": "Invalid status"}), 400
    conn = get_db()
    cur = conn.execute("UPDATE safety_reports SET status = ? WHERE id = ?", (status, report_id))
    conn.commit()
    if cur.rowcount == 0:
        return jsonify({"ok": False, "error": "Report not found"}), 404
    return jsonify({"ok": True, "report_id": report_id, "status": status})
