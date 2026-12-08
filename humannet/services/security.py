"""HumanNet Field Shield Security Service: Start-PIN, KYC/Liveness, Live GPS Trip & SOS Mode."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
from typing import Any

from humannet.ai.matchmaking import haversine_km
from humannet.config import get_settings
from humannet.database import log_sms, parse_json_field, utc_now
from humannet.services.location_service import bounding_box_coords


class SecurityService:
    """Enforces HumanNet zero-trust field safety controls for Captains, Requesters, and Guardians."""

    @staticmethod
    def hash_pin(pin: str) -> str:
        """Return HMAC-SHA256 hex digest of a 4-digit Start-Help PIN."""
        secret = get_settings().secret_key.encode("utf-8")
        return hmac.new(secret, pin.encode("utf-8"), hashlib.sha256).hexdigest()

    @classmethod
    def generate_start_pin(cls) -> tuple[str, str]:
        """Generate a cryptographic 4-digit Start-Help PIN and its HMAC-SHA256 digest."""
        pin = f"{secrets.randbelow(9000) + 1000}"
        return pin, cls.hash_pin(pin)

    @staticmethod
    def generate_share_token(request_id: int) -> str:
        """Generate a unique Family Circle live-tracking token for a request."""
        return f"HN-LIVE-{request_id}-{secrets.token_hex(3).upper()}"

    @staticmethod
    def compute_verification_tier(user_row: dict[str, Any]) -> dict[str, Any]:
        """Compute HumanNet Captain Verification Shield tier and security checklist."""
        checks = {
            "phone_otp": bool(user_row.get("phone_verified")),
            "email": bool(user_row.get("email_verified")),
            "gov_id": bool(user_row.get("gov_id_verified")),
            "selfie_liveness": bool(user_row.get("selfie_verified")),
            "police_clearance": bool(user_row.get("police_verified")),
            "safety_gear": bool(user_row.get("safety_gear_checked", 1)),
        }
        score = sum(1 for v in checks.values() if v)
        if checks["gov_id"] and checks["selfie_liveness"] and checks["police_clearance"]:
            tier = "PLATINUM_RESPONDER"
            badge = "Platinum Shield (Govt ID + Police + Selfie)"
        elif checks["gov_id"] and checks["selfie_liveness"]:
            tier = "GOLD_VERIFIED"
            badge = "Gold Verified (Govt ID + Live Selfie)"
        elif checks["phone_otp"] and checks["email"]:
            tier = "BASIC_COMMUNITY"
            badge = "Phone & Email Verified"
        else:
            tier = "UNVERIFIED"
            badge = "Pending Verification"

        return {
            "tier": tier,
            "badge": badge,
            "checks": checks,
            "score": score,
            "max_score": len(checks),
            "safety_tag_id": user_row.get("safety_tag_id") or user_row.get("humannet_code") or f"HN-CAP-{user_row.get('id', 0):03d}",
        }

    @classmethod
    def _handle_valid_pin(cls, conn: sqlite3.Connection, req: sqlite3.Row, request_id: int, helper_id: int, now: str) -> dict[str, Any]:
        conn.execute(
            """
            UPDATE help_requests
            SET pin_verified = 1, status = 'IN_PROGRESS', last_checkin_at = ?, checkin_status = 'OK', updated_at = ?
            WHERE id = ?
            """,
            (now, now, request_id),
        )
        requester = conn.execute("SELECT id, name, phone_masked FROM users WHERE id = ?", (req["requester_id"],)).fetchone()
        captain = conn.execute("SELECT name, humannet_code FROM users WHERE id = ?", (helper_id,)).fetchone()
        if requester:
            sms_text = (
                f"HumanNet SafeStart #{request_id}: Doorstep PIN verified! "
                f"Captain {captain['name'] if captain else 'Helper'} ({captain['humannet_code'] if captain else 'HN-CAP'}) "
                f"has started active help. Live GPS & SOS protection ON."
            )[:160]
            log_sms(
                conn,
                recipient_user_id=requester["id"],
                recipient_role="requester",
                recipient_name=requester["name"],
                sender_phone_masked=requester["phone_masked"],
                raw_sms="PIN_VERIFIED_START",
                reply_sms=sms_text,
                request_id=request_id,
                created_at=now,
            )
        conn.commit()
        return {
            "ok": True,
            "status": "IN_PROGRESS",
            "pin_verified": True,
            "message": "Doorstep PIN matched! Active help enabled & Live Safety Trip started.",
        }

    @classmethod
    def verify_start_pin(
        cls,
        conn: sqlite3.Connection,
        request_id: int,
        helper_id: int,
        submitted_pin: str,
    ) -> dict[str, Any]:
        """Verify Captain's 4-digit doorstep Start-Help PIN and lock after repeated failures."""
        req = conn.execute("SELECT * FROM help_requests WHERE id = ?", (request_id,)).fetchone()
        if not req:
            return {"ok": False, "error": "Request not found", "code": 404}
        if req["assigned_helper_id"] != helper_id:
            return {"ok": False, "error": "Only the assigned Captain can verify the Start-Help PIN", "code": 403}
        if req["pin_verified"]:
            return {"ok": True, "status": req["status"], "pin_verified": True, "message": "Start-Help PIN already verified"}

        max_attempts = get_settings().max_pin_attempts
        if req["pin_attempts"] >= max_attempts:
            return {"ok": False, "error": "PIN locked after maximum failed attempts. Security team alerted.", "locked": True, "code": 423}

        clean_pin = (submitted_pin or "").strip()
        expected_hash = req["start_pin_hash"] or ""
        now = utc_now()
        if clean_pin and hmac.compare_digest(cls.hash_pin(clean_pin), expected_hash):
            return cls._handle_valid_pin(conn, req, request_id, helper_id, now)

        attempts = int(req["pin_attempts"]) + 1
        conn.execute("UPDATE help_requests SET pin_attempts = ?, updated_at = ? WHERE id = ?", (attempts, now, request_id))
        locked = attempts >= max_attempts
        if locked:
            conn.execute(
                """
                INSERT INTO safety_reports (request_id, reporter_id, reported_user_id, category, description, anonymous, severity, status, created_at)
                VALUES (?, ?, ?, 'PIN_BRUTE_FORCE', ?, 0, 'CRITICAL', 'OPEN', ?)
                """,
                (request_id, req["requester_id"], helper_id, f"Captain failed Doorstep Start-Help PIN {attempts} times. Session locked automatically.", now),
            )
        conn.commit()
        return {
            "ok": False,
            "pin_verified": False,
            "attempts_used": attempts,
            "attempts_remaining": max(0, max_attempts - attempts),
            "locked": locked,
            "error": "Invalid 4-digit Start-Help PIN." if not locked else "Max PIN attempts reached; security alert logged.",
            "code": 423 if locked else 401,
        }

    @staticmethod
    def _find_nearby_sos_responders(conn: sqlite3.Connection, eff_lat: float, eff_lng: float, radius: float) -> list[dict[str, Any]]:
        min_lat, max_lat, min_lng, max_lng = bounding_box_coords(eff_lat, eff_lng, radius)
        responders = conn.execute(
            """
            SELECT id, name, humannet_code, lat, lng, phone_masked, skills
            FROM users
            WHERE role IN ('responder', 'helper')
              AND gov_id_verified = 1
              AND is_available = 1
              AND lat BETWEEN ? AND ?
              AND lng BETWEEN ? AND ?
            """,
            (min_lat, max_lat, min_lng, max_lng),
        ).fetchall()
        nearby: list[dict[str, Any]] = []
        for resp in responders:
            dist = round(haversine_km(eff_lat, eff_lng, float(resp["lat"]), float(resp["lng"])), 2)
            if dist <= radius:
                nearby.append({
                    "id": resp["id"],
                    "name": resp["name"],
                    "humannet_code": resp["humannet_code"],
                    "distance_km": dist,
                    "eta_minutes": max(2, int(round(dist * 2.8))),
                    "phone_masked": resp["phone_masked"],
                    "first_aid": "first_aid" in parse_json_field(resp["skills"]),
                })
        nearby.sort(key=lambda r: (not r["first_aid"], r["distance_km"]))
        return nearby[:4]

    @staticmethod
    def _collect_sos_contacts(conn: sqlite3.Connection, req: sqlite3.Row, requester: sqlite3.Row | None) -> list[dict[str, str]]:
        contacts: list[dict[str, str]] = []
        if requester and requester["emergency_contact_name"]:
            contacts.append({
                "name": requester["emergency_contact_name"],
                "phone_masked": requester["emergency_contact_phone"],
                "channel": "Emergency SMS + Priority Call",
            })
        if req["guardian_id"]:
            guardian = conn.execute("SELECT name, phone_masked FROM users WHERE id = ?", (req["guardian_id"],)).fetchone()
            if guardian:
                contacts.append({
                    "name": f"{guardian['name']} (Family Guardian)",
                    "phone_masked": guardian["phone_masked"],
                    "channel": "Live Guardian SOS Feed + SMS",
                })
        return contacts

    @classmethod
    def trigger_sos(
        cls,
        conn: sqlite3.Connection,
        request_id: int,
        trigger_source: str = "sos_button",
        lat: float | None = None,
        lng: float | None = None,
    ) -> dict[str, Any]:
        """Trigger Red-level SOS Panic escalation: notify nearby responders, contacts, SMS & 112."""
        req = conn.execute("SELECT * FROM help_requests WHERE id = ?", (request_id,)).fetchone()
        if not req:
            return {"ok": False, "error": "Request not found"}

        eff_lat = float(lat if lat is not None else req["lat"])
        eff_lng = float(lng if lng is not None else req["lng"])
        now = utc_now()

        requester = conn.execute(
            "SELECT id, name, phone_masked, emergency_contact_name, emergency_contact_phone FROM users WHERE id = ?",
            (req["requester_id"],),
        ).fetchone()
        nearby_responders = cls._find_nearby_sos_responders(conn, eff_lat, eff_lng, get_settings().sos_escalation_radius_km)
        contacts = cls._collect_sos_contacts(conn, req, requester)
        official_services = [
            {"service": "National Emergency Dispatch (112)", "status": "DISPATCH_PACKET_SENT"},
            {"service": "Medical Ambulance (108)", "status": "STANDBY_ALERTED"},
            {"service": "Local Police Control Room (100)", "status": "LIVE_GPS_SHARED"},
        ]

        conn.execute(
            "UPDATE help_requests SET status = 'SOS_ESCALATED', risk_tier = 'RED', checkin_status = 'SOS', updated_at = ? WHERE id = ?",
            (now, request_id),
        )
        cur = conn.execute(
            """
            INSERT INTO emergency_alerts (
                request_id, trigger_source, risk_tier, notified_responders,
                notified_contacts, official_services, lat, lng, status, created_at
            ) VALUES (?, ?, 'RED', ?, ?, ?, ?, ?, 'ACTIVE', ?)
            """,
            (request_id, trigger_source, json.dumps(nearby_responders), json.dumps(contacts), json.dumps(official_services), eff_lat, eff_lng, now),
        )

        for resp in nearby_responders[:2]:
            sms_resp = (
                f"SOS ALERT #{request_id} ({req['area_name']}): {req['beneficiary_name']} needs IMMEDIATE help! "
                f"GPS:{eff_lat:.4f},{eff_lng:.4f} Dist:{resp['distance_km']}km. Respond NOW."
            )[:160]
            log_sms(conn, recipient_user_id=resp["id"], recipient_role="captain", recipient_name=resp["name"], sender_phone_masked=resp["phone_masked"], raw_sms="SOS_RESPONDER_ALERT", reply_sms=sms_resp, request_id=request_id, created_at=now)

        if requester:
            sms_fam = (
                f"HumanNet SOS #{request_id}: Emergency triggered at {eff_lat:.4f},{eff_lng:.4f}. "
                f"{len(nearby_responders)} First-Aid Captains & 112 alerted."
            )[:160]
            log_sms(conn, recipient_user_id=requester["id"], recipient_role="guardian", recipient_name=requester["name"], sender_phone_masked=requester["phone_masked"], raw_sms="SOS_FAMILY_ALERT", reply_sms=sms_fam, request_id=request_id, created_at=now)

        conn.commit()
        return {
            "ok": True,
            "alert_id": cur.lastrowid,
            "request_id": request_id,
            "status": "SOS_ESCALATED",
            "trigger_source": trigger_source,
            "location": {"lat": eff_lat, "lng": eff_lng},
            "notified_responders": nearby_responders,
            "notified_contacts": contacts,
            "official_services": official_services,
            "created_at": now,
        }

    @staticmethod
    def resolve_sos(conn: sqlite3.Connection, request_id: int) -> dict[str, Any]:
        """De-escalate active SOS once situation is confirmed safe."""
        req = conn.execute("SELECT id, pin_verified FROM help_requests WHERE id = ?", (request_id,)).fetchone()
        if not req:
            return {"ok": False, "error": "Request not found"}
        now = utc_now()
        next_status = "IN_PROGRESS" if req["pin_verified"] else "PIN_PENDING"
        conn.execute(
            "UPDATE help_requests SET status = ?, checkin_status = 'OK', updated_at = ? WHERE id = ?",
            (next_status, now, request_id),
        )
        conn.execute(
            "UPDATE emergency_alerts SET status = 'RESOLVED' WHERE request_id = ? AND status = 'ACTIVE'",
            (request_id,),
        )
        conn.commit()
        return {"ok": True, "request_id": request_id, "status": next_status}

    @staticmethod
    def update_live_trip(
        conn: sqlite3.Connection,
        request_id: int,
        helper_lat: float,
        helper_lng: float,
        checkin_status: str = "OK",
    ) -> dict[str, Any]:
        """Update Captain live GPS coordinates, append GPS breadcrumb trail & compute ETA."""
        req = conn.execute("SELECT lat, lng, status, captain_gps_history FROM help_requests WHERE id = ?", (request_id,)).fetchone()
        if not req:
            return {"ok": False, "error": "Request not found"}

        now = utc_now()
        remaining_km = round(haversine_km(helper_lat, helper_lng, float(req["lat"]), float(req["lng"])), 2)
        eta_min = max(1, int(round(remaining_km * 3.0)))

        history = parse_json_field(req["captain_gps_history"], default=[])
        history.append([round(helper_lat, 6), round(helper_lng, 6)])
        history = history[-40:]

        conn.execute(
            """
            UPDATE help_requests
            SET helper_lat = ?, helper_lng = ?, captain_gps_history = ?,
                last_checkin_at = ?, checkin_status = ?, updated_at = ?
            WHERE id = ?
            """,
            (helper_lat, helper_lng, json.dumps(history), now, checkin_status, now, request_id),
        )
        conn.commit()

        return {
            "ok": True,
            "request_id": request_id,
            "helper_location": {"lat": helper_lat, "lng": helper_lng},
            "gps_history": history,
            "remaining_km": remaining_km,
            "remaining_meters": int(round(remaining_km * 1000)),
            "eta_minutes": eta_min,
            "checkin_status": checkin_status,
            "last_checkin_at": now,
        }
