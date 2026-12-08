"""Authentication, Mobile OTP, Location Geocoding, Navigation Routing & AI Assistant routes."""

from __future__ import annotations

from flask import jsonify, request, session

from humannet.config import get_settings
from humannet.database import get_db
from humannet.routes.shared import api_bp, assistant, current_user, json_result, login_required
from humannet.services.auth_service import AuthService, canonical_city
from humannet.services.location_service import (
    fetch_navigation_route,
    forward_geocode_address,
    normalize_pincode,
    resolve_location_payload,
    reverse_geocode_coords,
    validate_location_fields,
)
from humannet.services.security import SecurityService


@api_bp.get("/health")
def health_check():
    """Health check endpoint."""
    return jsonify({"status": "ok", "service": "HumanNet.AI", "version": "2.2.0"})


@api_bp.get("/auth/me")
def auth_me():
    """Return current authenticated user profile and verification tier."""
    user = current_user()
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
    return json_result(result)


@api_bp.post("/auth/verify-mobile-otp")
def verify_mobile_otp():
    """Verify 6-digit Mobile OTP."""
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    result = AuthService.verify_mobile_otp(conn, str(payload.get("phone") or ""), str(payload.get("otp") or ""))
    return json_result(result)


@api_bp.post("/auth/signup")
def auth_signup():
    """Requester / Family Guardian signup with Mobile OTP verification."""
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    result = AuthService.signup_requester(conn, payload)
    if not result.get("ok"):
        return json_result(result)
    user = result["user"]
    session.permanent = True
    session["user_id"] = user["id"]
    session["role"] = user["role"]
    return jsonify({"ok": True, "user": user}), 201


@api_bp.post("/auth/login")
def auth_login():
    """Sign in via role-locked Requester, Captain, or Authority Admin portal."""
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    result = AuthService.login(conn, payload)
    if not result.get("ok"):
        return json_result(result, err_code=401)
    user = result["user"]
    session.permanent = True
    session["user_id"] = user["id"]
    session["role"] = user["role"]
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    user["verification"] = SecurityService.compute_verification_tier(dict(row))
    return jsonify({"ok": True, "user": user})


@api_bp.post("/auth/forgot-password")
def auth_forgot_password():
    """Request a 6-digit password reset OTP via SMS."""
    payload = request.get_json(silent=True) or {}
    result = AuthService.request_password_reset(get_db(), payload)
    return json_result(result)


@api_bp.post("/auth/reset-password")
def auth_reset_password():
    """Reset password after validating the SMS OTP."""
    payload = request.get_json(silent=True) or {}
    result = AuthService.reset_password(get_db(), payload)
    return json_result(result)


@api_bp.post("/auth/logout")
def auth_logout():
    """Clear current user session."""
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
    """Enable/disable GPS & automatically update user/Captain location fields and coordinates."""
    user = current_user()
    payload = request.get_json(silent=True) or {}
    ok_loc, loc_err = validate_location_fields(payload, require_full=False)
    if not ok_loc:
        return jsonify({"ok": False, "error": loc_err}), 400

    gps_enabled = 1 if payload.get("gps_enabled", True) else 0
    has_coords = payload.get("lat") is not None and payload.get("lng") is not None
    has_address = any(str(payload.get(k) or "").strip() for k in ("city", "district", "pincode"))

    if has_coords or has_address:
        loc_in = dict(payload)
        if has_coords:
            loc_in.setdefault("country", user["country"] or "India")
        loc = resolve_location_payload(
            loc_in,
            fallback_user=dict(user) if has_coords else None,
            default_city_fallback=user["city"],
        )
        if has_coords and payload.get("city"):
            loc["city"] = canonical_city(str(payload["city"]))
        if not loc["area_name"] and has_coords:
            loc["area_name"] = f"{loc['city']} Live GPS"
    else:
        loc = {
            "country": user["country"] or "India",
            "state": user["state"] or "",
            "district": user["district"] or "",
            "city": user["city"],
            "pincode": normalize_pincode(user["pincode"] or ""),
            "lat": float(user["lat"]),
            "lng": float(user["lng"]),
            "area_name": user["area_name"],
        }

    conn = get_db()
    conn.execute(
        """
        UPDATE users
        SET gps_enabled = ?, country = ?, state = ?, district = ?, city = ?, pincode = ?, lat = ?, lng = ?, area_name = ?
        WHERE id = ?
        """,
        (
            gps_enabled,
            loc["country"],
            loc["state"],
            loc["district"],
            loc["city"],
            loc["pincode"],
            loc["lat"],
            loc["lng"],
            loc["area_name"],
            user["id"],
        ),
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
    return jsonify(fetch_navigation_route(s_lat, s_lng, e_lat, e_lng, profile=profile, osrm_base_url=osrm_url))


@api_bp.post("/ai/assistant")
@login_required
def ai_assistant_chat():
    """Fast, accurate, area-aware AI Help Assistant endpoint."""
    user = current_user()
    payload = request.get_json(silent=True) or {}
    query = str(payload.get("message") or payload.get("query") or "").strip()
    if not query:
        return jsonify({"ok": False, "error": "Please type a question for the AI Assistant."}), 400
    result = assistant.answer(get_db(), dict(user), query)
    return jsonify(result), (200 if result.get("ok") else 400)
