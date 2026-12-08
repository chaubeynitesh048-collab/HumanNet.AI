"""Captain Directory, Government ID Proof Onboarding & Profile Availability routes."""

from __future__ import annotations

import json
import sqlite3
from flask import jsonify, request
from werkzeug.security import generate_password_hash

from humannet.ai.matchmaking import haversine_km
from humannet.database import get_db, hash_identifier, parse_json_field, utc_now
from humannet.routes.shared import api_bp, current_user, login_required, roles_required
from humannet.services.auth_service import AuthService, canonical_city, mask_phone, normalize_phone, validate_and_mask_gov_id
from humannet.services.location_service import (
    bounding_box_coords,
    forward_geocode_address,
    is_in_same_area,
    resolve_location_payload,
    validate_location_fields,
)
from humannet.services.security import SecurityService

_HELPER_DIR_COLUMNS = (
    "id, name, humannet_code, role, gender, phone_masked, country, state, district, city, pincode, "
    "lat, lng, area_name, gps_enabled, languages, skills, certifications, availability_window, is_available, "
    "trust_score, completed_requests, response_time_min, reliability_pct, karma_points, bio, "
    "phone_verified, email_verified, gov_id_verified, gov_id_type, gov_id_number_masked, "
    "selfie_verified, police_verified, safety_tag_id, safety_gear_checked"
)


def _resolve_helper_ref_location(user) -> tuple[dict | None, tuple | None]:
    """Determine reference location for strict area-only Captain filtering."""
    city_filter = request.args.get("city")
    lat_arg = request.args.get("lat")
    lng_arg = request.args.get("lng")
    scope = request.args.get("scope", "")

    if scope == "all" and user["role"] == "community_admin":
        return None, None
    if lat_arg is not None and lng_arg is not None:
        try:
            ref_lat, ref_lng = float(lat_arg), float(lng_arg)
        except ValueError:
            return None, (jsonify({"ok": False, "error": "Invalid lat/lng parameters"}), 400)
        return {
            "lat": ref_lat,
            "lng": ref_lng,
            "city": canonical_city(city_filter) if city_filter else user["city"],
            "district": user["district"],
            "state": user["state"],
            "pincode": user["pincode"],
        }, None
    if city_filter:
        geo = forward_geocode_address(city=canonical_city(city_filter))
        return {
            "lat": geo["lat"],
            "lng": geo["lng"],
            "city": canonical_city(city_filter),
            "district": geo["district"],
            "state": geo["state"],
            "pincode": geo["pincode"],
        }, None
    return dict(user), None


def _serialize_helper_card(d: dict, ref_loc: dict | None) -> dict:
    dist_km = (
        round(haversine_km(float(ref_loc["lat"]), float(ref_loc["lng"]), float(d["lat"]), float(d["lng"])), 2)
        if ref_loc is not None
        else None
    )
    return {
        "id": d["id"],
        "name": d["name"],
        "humannet_code": d["humannet_code"],
        "role": d["role"],
        "gender": d["gender"],
        "phone_masked": d["phone_masked"],
        "country": d["country"],
        "state": d["state"],
        "district": d["district"],
        "city": d["city"],
        "pincode": d["pincode"],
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
    }


@api_bp.get("/helpers")
@login_required
def list_helpers():
    """List verified Captains strictly scoped to the user's current local area / GPS zone."""
    user = current_user()
    ref_loc, err_resp = _resolve_helper_ref_location(user)
    if err_resp is not None:
        return err_resp

    conn = get_db()
    if ref_loc is not None:
        min_lat, max_lat, min_lng, max_lng = bounding_box_coords(float(ref_loc["lat"]), float(ref_loc["lng"]), 25.0)
        rows = conn.execute(
            f"""
            SELECT {_HELPER_DIR_COLUMNS}
            FROM users
            WHERE role IN ('helper', 'responder')
              AND (
                (lat BETWEEN ? AND ? AND lng BETWEEN ? AND ?)
                OR (pincode != '' AND pincode = ?)
                OR LOWER(city) = LOWER(?)
                OR LOWER(district) = LOWER(?)
              )
            ORDER BY trust_score DESC
            """,
            (
                min_lat, max_lat, min_lng, max_lng,
                str(ref_loc.get("pincode") or ""),
                str(ref_loc.get("city") or ""),
                str(ref_loc.get("district") or ""),
            ),
        ).fetchall()
    else:
        rows = conn.execute(
            f"SELECT {_HELPER_DIR_COLUMNS} FROM users WHERE role IN ('helper', 'responder') ORDER BY trust_score DESC"
        ).fetchall()

    helpers = [
        _serialize_helper_card(d, ref_loc)
        for d in (dict(r) for r in rows)
        if ref_loc is None or is_in_same_area(ref_loc, d, max_radius_km=25.0)
    ]
    if ref_loc is not None:
        helpers.sort(key=lambda h: (h["distance_km"] if h["distance_km"] is not None else 999.0, -h["trust_score"]))
    return jsonify({"ok": True, "helpers": helpers})


def _validate_captain_registration(conn, payload: dict) -> tuple[dict | None, tuple | None]:
    """Validate Captain onboarding fields, Mobile OTP, Govt ID proof, Selfie Liveness & uniqueness."""
    name = (payload.get("name") or "").strip()
    phone = normalize_phone(str(payload.get("phone") or ""))
    password = str(payload.get("password") or "")
    if not name or len(phone) < 10 or len(password) < 6:
        return None, (jsonify({"ok": False, "error": "Name, valid 10-digit mobile number, and 6+ char password are required."}), 400)

    ok_loc, loc_err = validate_location_fields(payload, require_full=False)
    if not ok_loc:
        return None, (jsonify({"ok": False, "error": loc_err}), 400)

    otp_code = payload.get("otp_code")
    if otp_code is not None or payload.get("require_otp", True):
        ok_otp, otp_err = AuthService.ensure_mobile_verified(conn, phone, str(otp_code or "") if otp_code else None)
        if not ok_otp:
            return None, (jsonify({"ok": False, "error": otp_err}), 400)

    gov_id_type = str(payload.get("gov_id_type") or "Aadhaar")
    ok_id, id_masked_or_err, id_hash = validate_and_mask_gov_id(gov_id_type, str(payload.get("gov_id_number") or ""))
    if not ok_id:
        return None, (jsonify({"ok": False, "error": id_masked_or_err}), 400)

    gov_id_doc_name = (payload.get("gov_id_doc_name") or "").strip()
    if not gov_id_doc_name:
        return None, (jsonify({"ok": False, "error": "Please upload/attach Government ID Proof document for verification."}), 400)
    if not bool(payload.get("selfie_verified", False)):
        return None, (jsonify({"ok": False, "error": "Live Selfie Liveness verification must be completed to become a Captain."}), 400)
    if conn.execute("SELECT id FROM users WHERE phone_raw = ?", (phone,)).fetchone():
        return None, (jsonify({"ok": False, "error": "This mobile number is already permanently registered. Duplicate accounts are blocked."}), 409)

    return {
        "name": name,
        "phone": phone,
        "password": password,
        "gov_id_type": gov_id_type,
        "id_masked": id_masked_or_err,
        "id_hash": id_hash,
        "gov_id_doc_name": gov_id_doc_name,
    }, None


@api_bp.post("/helpers/register")
def register_helper():
    """Onboard a new verified Captain requiring Mobile OTP, Location, Govt ID Proof & Selfie Liveness."""
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    valid, err_resp = _validate_captain_registration(conn, payload)
    if err_resp is not None:
        return err_resp

    loc = resolve_location_payload(payload)
    phone = valid["phone"]
    certs = list(payload.get("certifications") or [])
    certs.extend([f"{valid['gov_id_type']} Verified ({valid['id_masked']})", "Live Selfie Liveness"])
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
                valid["name"],
                payload.get("role", "helper") if payload.get("role") in ("helper", "responder") else "helper",
                f"HN-CAP-TMP-{phone[-4:]}",
                generate_password_hash(valid["password"]),
                payload.get("gender", "any"),
                phone,
                mask_phone(phone),
                hash_identifier(phone),
                payload.get("email", f"{valid['name'].lower().replace(' ', '.')}@humannet.in"),
                loc["country"], loc["state"], loc["district"], loc["city"], loc["pincode"], loc["lat"], loc["lng"], loc["area_name"],
                json.dumps(payload.get("languages") or ["Hindi", "English"]),
                json.dumps(payload.get("skills") or ["first_aid", "elder_care"]),
                json.dumps(certs),
                payload.get("availability_window", "9:00 AM - 9:00 PM"),
                valid["gov_id_type"], valid["id_masked"], valid["id_hash"], valid["gov_id_doc_name"],
                1 if payload.get("police_verified", True) else 0,
                payload.get("emergency_contact_name", "Family Contact"),
                payload.get("emergency_contact_phone", "+91-XXXX-1100"),
                payload.get("bio", f"ID-verified HumanNet Captain serving {loc['city']} ({loc['district']})."),
                utc_now(),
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
        "gov_id_number_masked": valid["id_masked"],
        "country": loc["country"], "state": loc["state"], "district": loc["district"],
        "city": loc["city"], "pincode": loc["pincode"], "lat": loc["lat"], "lng": loc["lng"],
        "verification": SecurityService.compute_verification_tier(row),
    }), 201


@api_bp.patch("/helpers/<int:helper_id>/availability")
@roles_required("helper", "responder", "community_admin")
def update_helper_availability(helper_id: int):
    """Toggle a Captain's online/offline availability or skills (locked to owner or admin)."""
    user = current_user()
    if user["role"] != "community_admin" and user["id"] != helper_id:
        return jsonify({"ok": False, "error": "Profile locked: you can only modify your own Captain profile."}), 403

    payload = request.get_json(silent=True) or {}
    conn = get_db()
    row = conn.execute("SELECT is_available, skills FROM users WHERE id = ?", (helper_id,)).fetchone()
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
