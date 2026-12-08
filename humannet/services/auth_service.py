"""Role-based authentication, mobile OTP verification, ID validation & profile locking."""

from __future__ import annotations

import hashlib
import re
import secrets
import sqlite3
from typing import Any
from werkzeug.security import check_password_hash, generate_password_hash

from humannet.ai.matchmaking import haversine_km
from humannet.database import parse_json_field, utc_now
from humannet.services.location_service import (
    INDIA_LOCATION_HUBS,
    forward_geocode_address,
    normalize_pincode,
    reverse_geocode_coords,
    validate_location_fields,
)


CITY_PRESETS: dict[str, tuple[float, float, str]] = {
    "Delhi": (28.6280, 77.2185, "Connaught Place, Delhi"),
    "Banaras": (25.3025, 82.9945, "Godowlia / Sigra, Banaras"),
    "Varanasi": (25.3025, 82.9945, "Godowlia / Sigra, Banaras"),
    "Lucknow": (26.8467, 80.9462, "Hazratganj, Lucknow"),
    "Mumbai": (19.0760, 72.8777, "Dadar, Mumbai"),
}


def canonical_city(name: str | None) -> str:
    clean = (name or "").strip().lower()
    if clean in ("banaras", "varanasi", "kashi"):
        return "Banaras"
    if clean in ("delhi", "new delhi", "ncr"):
        return "Delhi"
    if clean in INDIA_LOCATION_HUBS:
        return INDIA_LOCATION_HUBS[clean]["city"]
    return (name or "").strip() or "Delhi"


def infer_city_from_coords(lat: float, lng: float) -> str:
    """Infer nearest city/zone from GPS coordinates using location service."""
    geo = reverse_geocode_coords(lat, lng)
    return canonical_city(geo.get("city") or "Local GPS Zone")


def normalize_phone(phone: str) -> str:
    """Extract last 10 digits for consistent Indian mobile matching."""
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    return digits[-10:] if len(digits) >= 10 else digits


def mask_phone(phone: str) -> str:
    digits = normalize_phone(phone)
    return f"+91-XXXX-{digits[-4:] if len(digits) >= 4 else '0000'}"


def hash_value(val: str) -> str:
    return hashlib.sha256(val.encode("utf-8")).hexdigest()[:16]


def validate_and_mask_gov_id(id_type: str, id_number: str) -> tuple[bool, str, str]:
    """Validate Aadhaar / PAN / Driving License / Voter ID format and return (ok, masked_or_err, hash)."""
    clean_type = (id_type or "").strip().lower()
    raw = re.sub(r"[\s-]", "", (id_number or "").strip().upper())
    if not raw:
        return False, "Government ID proof number is required.", ""

    if "aadhaar" in clean_type:
        if not re.fullmatch(r"\d{12}", raw):
            return False, "Aadhaar number must be exactly 12 digits.", ""
        return True, f"XXXX-XXXX-{raw[-4:]}", hash_value(raw)

    if "pan" in clean_type:
        if not re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", raw):
            return False, "PAN number must follow 10-character format (e.g., ABCDE1234F).", ""
        return True, f"{raw[:2]}XXX-XXXX-{raw[-1]}", hash_value(raw)

    if len(raw) < 6:
        return False, "Driving License / Voter ID number must be at least 6 characters.", ""
    return True, f"ID-XXXX-{raw[-4:]}", hash_value(raw)


class AuthService:
    """Handles locked portal logins, mobile OTP verification, signup, and OTP password reset."""

    @staticmethod
    def safe_user_dict(row: sqlite3.Row) -> dict[str, Any]:
        """Serialize user without exposing password hashes or OTP secrets."""
        keys = set(row.keys())
        return {
            "id": row["id"],
            "name": row["name"],
            "role": row["role"],
            "humannet_code": row["humannet_code"],
            "gender": row["gender"],
            "phone_masked": row["phone_masked"],
            "email": row["email"],
            "country": row["country"] if "country" in keys else "India",
            "state": row["state"] if "state" in keys else "",
            "district": row["district"] if "district" in keys else "",
            "city": row["city"],
            "pincode": row["pincode"] if "pincode" in keys else "",
            "lat": row["lat"],
            "lng": row["lng"],
            "area_name": row["area_name"],
            "gps_enabled": bool(row["gps_enabled"]),
            "languages": parse_json_field(row["languages"]),
            "skills": parse_json_field(row["skills"]),
            "certifications": parse_json_field(row["certifications"]),
            "availability_window": row["availability_window"],
            "is_available": bool(row["is_available"]),
            "trust_score": row["trust_score"],
            "completed_requests": row["completed_requests"],
            "response_time_min": row["response_time_min"],
            "reliability_pct": row["reliability_pct"],
            "gov_id_type": row["gov_id_type"],
            "gov_id_number_masked": row["gov_id_number_masked"],
            "gov_id_doc_name": row["gov_id_doc_name"],
            "safety_tag_id": row["safety_tag_id"],
            "karma_points": row["karma_points"],
            "bio": row["bio"],
        }

    @classmethod
    def send_mobile_otp(cls, conn: sqlite3.Connection, phone_raw: str, check_unique: bool = False) -> dict[str, Any]:
        """Generate & deliver a 6-digit Mobile Verification OTP via HumanNet SMS."""
        phone = normalize_phone(phone_raw)
        if len(phone) < 10:
            return {"ok": False, "error": "Please enter a valid 10-digit mobile number.", "code": 400}

        if check_unique:
            existing = conn.execute("SELECT id, role FROM users WHERE phone_raw = ?", (phone,)).fetchone()
            if existing:
                return {
                    "ok": False,
                    "error": "This mobile number is already permanently registered. Duplicate accounts with the same number are not allowed — please Sign In.",
                    "code": 409,
                }

        otp = f"{secrets.randbelow(900000) + 100000}"
        now = utc_now()
        conn.execute("INSERT INTO mobile_otps (phone_raw, otp_code, verified, created_at) VALUES (?, ?, 0, ?)", (phone, otp, now))
        sms_msg = f"HumanNet Mobile Verification OTP: {otp}. Valid for 10 mins. Do not share."
        conn.execute(
            """
            INSERT INTO sms_logs (direction, recipient_user_id, recipient_role, recipient_name, sender_phone_masked, raw_sms, reply_sms, request_id, created_at)
            VALUES ('OUTBOUND', NULL, 'mobile_otp', 'Verification User', ?, 'MOBILE_OTP_VERIFY', ?, NULL, ?)
            """,
            (mask_phone(phone), sms_msg, now),
        )
        conn.commit()
        return {
            "ok": True,
            "phone_masked": mask_phone(phone),
            "demo_otp": otp,
            "message": f"6-digit verification OTP sent to {mask_phone(phone)}.",
        }

    @classmethod
    def verify_mobile_otp(cls, conn: sqlite3.Connection, phone_raw: str, otp_code: str) -> dict[str, Any]:
        """Verify 6-digit mobile OTP."""
        phone = normalize_phone(phone_raw)
        clean_otp = (otp_code or "").strip()
        if len(phone) < 10 or not clean_otp:
            return {"ok": False, "error": "Mobile number and 6-digit OTP are required.", "code": 400}

        row = conn.execute(
            "SELECT * FROM mobile_otps WHERE phone_raw = ? ORDER BY id DESC LIMIT 1",
            (phone,),
        ).fetchone()
        if not row or row["otp_code"] != clean_otp:
            return {"ok": False, "error": "Invalid Mobile OTP. Please check and retry.", "code": 400}

        conn.execute("UPDATE mobile_otps SET verified = 1 WHERE id = ?", (row["id"],))
        conn.commit()
        return {"ok": True, "phone_masked": mask_phone(phone), "verified": True}

    @classmethod
    def ensure_mobile_verified(cls, conn: sqlite3.Connection, phone: str, otp_code: str | None = None) -> tuple[bool, str]:
        """Verify mobile OTP either via submitted otp_code or prior verified OTP record."""
        if otp_code:
            res = cls.verify_mobile_otp(conn, phone, otp_code)
            return res["ok"], res.get("error", "")
        row = conn.execute(
            "SELECT verified FROM mobile_otps WHERE phone_raw = ? ORDER BY id DESC LIMIT 1",
            (phone,),
        ).fetchone()
        if row and row["verified"]:
            return True, ""
        return False, "Mobile number OTP verification is required before registering."

    @classmethod
    def signup_requester(cls, conn: sqlite3.Connection, payload: dict[str, Any]) -> dict[str, Any]:
        name = (payload.get("name") or "").strip()
        phone = normalize_phone(str(payload.get("phone") or ""))
        password = str(payload.get("password") or "")
        role = payload.get("role", "requester")
        if role not in ("requester", "family_guardian"):
            role = "requester"

        if not name or len(phone) < 10 or len(password) < 6:
            return {"ok": False, "error": "Name, valid 10-digit mobile number, and 6+ char password are required.", "code": 400}

        ok_loc, loc_err = validate_location_fields(payload, require_full=False)
        if not ok_loc:
            return {"ok": False, "error": loc_err, "code": 400}

        # Enforce mobile OTP verification when otp_code or require_otp is active
        otp_code = payload.get("otp_code")
        if otp_code is not None or payload.get("require_otp", True):
            ok_otp, otp_err = cls.ensure_mobile_verified(conn, phone, str(otp_code or "") if otp_code else None)
            if not ok_otp:
                return {"ok": False, "error": otp_err, "code": 400}

        existing = conn.execute("SELECT id FROM users WHERE phone_raw = ?", (phone,)).fetchone()
        if existing:
            return {"ok": False, "error": "This mobile number is already permanently registered. Please sign in instead.", "code": 409}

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

        gps_enabled = 1 if payload.get("gps_enabled", True) else 0

        now = utc_now()
        pw_hash = generate_password_hash(password)
        temp_code = f"HN-REQ-{secrets.randbelow(900) + 100}-{secrets.token_hex(1).upper()}"
        try:
            cur = conn.execute(
                """
                INSERT INTO users (
                    name, role, humannet_code, password_hash, gender,
                    phone_raw, phone_masked, phone_hash, email,
                    country, state, district, city, pincode, lat, lng, area_name, gps_enabled,
                    emergency_contact_name, emergency_contact_phone, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    role,
                    temp_code,
                    pw_hash,
                    payload.get("gender", "any"),
                    phone,
                    mask_phone(phone),
                    hash_value(phone),
                    payload.get("email", f"{phone}@humannet.in"),
                    country,
                    state,
                    district,
                    city,
                    pincode,
                    lat,
                    lng,
                    area_name,
                    gps_enabled,
                    payload.get("emergency_contact_name", "Emergency Contact"),
                    payload.get("emergency_contact_phone", mask_phone(phone)),
                    now,
                ),
            )
        except sqlite3.IntegrityError:
            return {"ok": False, "error": "This mobile number is already permanently registered.", "code": 409}

        new_id = int(cur.lastrowid)
        final_code = f"HN-REQ-{100 + new_id}"
        conn.execute("UPDATE users SET humannet_code = ?, safety_tag_id = ? WHERE id = ?", (final_code, final_code, new_id))
        conn.commit()
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (new_id,)).fetchone()
        return {"ok": True, "user": cls.safe_user_dict(user_row), "code": 201}

    @classmethod
    def login(cls, conn: sqlite3.Connection, payload: dict[str, Any]) -> dict[str, Any]:
        portal = str(payload.get("portal") or "requester").lower()
        phone = normalize_phone(str(payload.get("phone") or ""))
        password = str(payload.get("password") or "")
        humannet_code = (payload.get("humannet_code") or "").strip().upper()

        if len(phone) < 10 or not password:
            return {"ok": False, "error": "Valid 10-digit mobile number and password are required.", "code": 400}

        if portal in ("captain", "helper", "responder"):
            if humannet_code:
                row = conn.execute(
                    "SELECT * FROM users WHERE humannet_code = ? AND phone_raw = ? AND role IN ('helper', 'responder')",
                    (humannet_code, phone),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM users WHERE phone_raw = ? AND role IN ('helper', 'responder')",
                    (phone,),
                ).fetchone()
            if not row or not check_password_hash(row["password_hash"], password):
                return {"ok": False, "error": "Invalid Captain HumanNet Code, mobile number, or password.", "code": 401}
            return {"ok": True, "user": cls.safe_user_dict(row)}

        if portal in ("admin", "community_admin", "authority"):
            if not humannet_code:
                return {"ok": False, "error": "Authority HumanNet Code (e.g. HN-ADM-001) is required.", "code": 400}
            row = conn.execute(
                "SELECT * FROM users WHERE humannet_code = ? AND phone_raw = ? AND role = 'community_admin'",
                (humannet_code, phone),
            ).fetchone()
            if not row or not check_password_hash(row["password_hash"], password):
                return {"ok": False, "error": "Invalid Authority Code, mobile number, or password.", "code": 401}
            return {"ok": True, "user": cls.safe_user_dict(row)}

        row = conn.execute(
            "SELECT * FROM users WHERE phone_raw = ? AND role IN ('requester', 'family_guardian')",
            (phone,),
        ).fetchone()
        if not row or not check_password_hash(row["password_hash"], password):
            return {"ok": False, "error": "Invalid mobile number or password.", "code": 401}
        return {"ok": True, "user": cls.safe_user_dict(row)}

    @classmethod
    def request_password_reset(cls, conn: sqlite3.Connection, payload: dict[str, Any]) -> dict[str, Any]:
        phone = normalize_phone(str(payload.get("phone") or ""))
        code = (payload.get("humannet_code") or "").strip().upper()
        if code:
            row = conn.execute("SELECT * FROM users WHERE phone_raw = ? AND humannet_code = ?", (phone, code)).fetchone()
        else:
            row = conn.execute("SELECT * FROM users WHERE phone_raw = ?", (phone,)).fetchone()

        if not row:
            return {"ok": False, "error": "No matching account found for that mobile / HumanNet Code.", "code": 404}

        otp = f"{secrets.randbelow(900000) + 100000}"
        now = utc_now()
        conn.execute("UPDATE users SET otp_reset_code = ? WHERE id = ?", (otp, row["id"]))
        sms_msg = f"HumanNet Password Reset OTP for {row['humannet_code']}: {otp}. Never share this OTP."
        conn.execute(
            """
            INSERT INTO sms_logs (direction, recipient_user_id, recipient_role, recipient_name, sender_phone_masked, raw_sms, reply_sms, request_id, created_at)
            VALUES ('OUTBOUND', ?, ?, ?, 'HN-AUTH', 'PASSWORD_RESET_OTP', ?, NULL, ?)
            """,
            (row["id"], row["role"], row["name"], sms_msg, now),
        )
        conn.commit()
        return {
            "ok": True,
            "message": "6-digit Reset OTP sent via HumanNet SMS.",
            "demo_otp": otp,
            "phone_masked": row["phone_masked"],
        }

    @classmethod
    def reset_password(cls, conn: sqlite3.Connection, payload: dict[str, Any]) -> dict[str, Any]:
        phone = normalize_phone(str(payload.get("phone") or ""))
        otp = (payload.get("otp") or "").strip()
        new_password = str(payload.get("new_password") or "")
        code = (payload.get("humannet_code") or "").strip().upper()

        if len(new_password) < 6 or not otp:
            return {"ok": False, "error": "OTP and new password (6+ chars) are required.", "code": 400}

        if code:
            row = conn.execute("SELECT * FROM users WHERE phone_raw = ? AND humannet_code = ?", (phone, code)).fetchone()
        else:
            row = conn.execute("SELECT * FROM users WHERE phone_raw = ?", (phone,)).fetchone()

        if not row or not row["otp_reset_code"] or row["otp_reset_code"] != otp:
            return {"ok": False, "error": "Invalid or expired Reset OTP.", "code": 400}

        new_hash = generate_password_hash(new_password)
        conn.execute("UPDATE users SET password_hash = ?, otp_reset_code = '' WHERE id = ?", (new_hash, row["id"]))
        conn.commit()
        return {"ok": True, "message": "Password updated successfully. You can now sign in."}
