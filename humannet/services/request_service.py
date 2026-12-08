"""End-to-end help request lifecycle service combining Hybrid AI, GPS Zone Filtering & SMS alerts."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from humannet.ai import MatchmakingAI, NeedInterpreterAI, RiskUrgencyAI, SafetyGuardianAI
from humannet.database import parse_json_field, utc_now
from humannet.services.auth_service import CITY_PRESETS, canonical_city, infer_city_from_coords
from humannet.services.location_service import forward_geocode_address, normalize_pincode, reverse_geocode_coords
from humannet.services.security import SecurityService


class RequestService:
    """Manages creation, local GPS area matching, Captain SMS alerts, PIN, masked chat, and trust updates."""

    def __init__(self) -> None:
        self.interpreter = NeedInterpreterAI()
        self.risk_ai = RiskUrgencyAI()
        self.matcher = MatchmakingAI()
        self.guardian = SafetyGuardianAI()

    @staticmethod
    def serialize_request(row: sqlite3.Row, viewer_role: str = "requester") -> dict[str, Any]:
        """Convert DB row to JSON-safe dict; strictly hide Start-PIN from Captains/Helpers."""
        keys = set(row.keys())
        data = {
            "id": row["id"],
            "requester_id": row["requester_id"],
            "guardian_id": row["guardian_id"],
            "beneficiary_name": row["beneficiary_name"],
            "raw_text": row["raw_text"],
            "channel": row["channel"],
            "need_type": row["need_type"],
            "tasks": parse_json_field(row["tasks"]),
            "urgency_level": row["urgency_level"],
            "risk_tier": row["risk_tier"],
            "risk_score": row["risk_score"],
            "risk_reasons": parse_json_field(row["risk_reasons"]),
            "skills_required": parse_json_field(row["skills_required"]),
            "language_preference": row["language_preference"],
            "accessibility_needs": parse_json_field(row["accessibility_needs"]),
            "female_helper_preferred": bool(row["female_helper_preferred"]),
            "radius_km": row["radius_km"],
            "country": row["country"] if "country" in keys else "India",
            "state": row["state"] if "state" in keys else "",
            "district": row["district"] if "district" in keys else "",
            "city": row["city"],
            "pincode": row["pincode"] if "pincode" in keys else "",
            "gps_enabled": bool(row["gps_enabled"]),
            "lat": row["lat"],
            "lng": row["lng"],
            "area_name": row["area_name"],
            "duration_minutes": row["duration_minutes"],
            "status": row["status"],
            "assigned_helper_id": row["assigned_helper_id"],
            "pin_attempts": row["pin_attempts"],
            "pin_verified": bool(row["pin_verified"]),
            "live_share_token": row["live_share_token"],
            "helper_lat": row["helper_lat"],
            "helper_lng": row["helper_lng"],
            "captain_gps_history": parse_json_field(row["captain_gps_history"]),
            "last_checkin_at": row["last_checkin_at"],
            "checkin_status": row["checkin_status"],
            "ai_confidence": row["ai_confidence"],
            "ai_provider": row["ai_provider"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
        if viewer_role in ("requester", "family_guardian", "community_admin"):
            data["start_pin"] = row["start_pin_plain"]
        return data

    @staticmethod
    def _log_sms(
        conn: sqlite3.Connection,
        recipient_user_id: int | None,
        recipient_role: str,
        recipient_name: str,
        phone_masked: str,
        raw_sms: str,
        reply_sms: str,
        request_id: int | None,
    ) -> None:
        conn.execute(
            """
            INSERT INTO sms_logs (
                direction, recipient_user_id, recipient_role, recipient_name,
                sender_phone_masked, raw_sms, reply_sms, request_id, created_at
            ) VALUES ('OUTBOUND', ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (recipient_user_id, recipient_role, recipient_name, phone_masked, raw_sms, reply_sms, request_id, utc_now()),
        )

    def create_request(self, conn: sqlite3.Connection, payload: dict[str, Any]) -> dict[str, Any]:
        """Run Safety Guardian + Need Interpreter + Risk Triage + Local GPS Matchmaking + Captain SMS Alerts."""
        raw_text = (payload.get("raw_text") or "").strip()
        if not raw_text:
            return {"ok": False, "error": "Please describe what help is needed.", "code": 400}

        safety_scan = self.guardian.scan_text(raw_text, allow_personal_contact=False)
        if safety_scan.verdict == "BLOCKED":
            now = utc_now()
            conn.execute(
                """
                INSERT INTO safety_reports (request_id, reporter_id, reported_user_id, category, description, anonymous, severity, status, created_at)
                VALUES (NULL, ?, ?, ?, ?, 0, ?, 'OPEN', ?)
                """,
                (
                    payload.get("requester_id", 1),
                    payload.get("requester_id", 1),
                    ",".join(safety_scan.threat_categories),
                    f"Blocked unsafe request: {safety_scan.explanation}",
                    safety_scan.severity,
                    now,
                ),
            )
            conn.commit()
            return {
                "ok": False,
                "blocked_by_safety_ai": True,
                "safety_scan": safety_scan.to_dict(),
                "error": safety_scan.explanation,
                "code": 400,
            }

        interpreted = self.interpreter.interpret(
            raw_text,
            need_type=payload.get("need_type"),
            urgency_hint=payload.get("urgency_hint"),
            radius_km=payload.get("radius_km"),
            language_preference=payload.get("language_preference"),
            accessibility_needs=payload.get("accessibility_needs"),
            female_helper_preferred=payload.get("female_helper_preferred", False),
            duration_minutes=payload.get("duration_minutes"),
        )

        channel = str(payload.get("channel") or "web")
        force_emergency = bool(payload.get("force_emergency", False))
        risk = self.risk_ai.assess(raw_text, interpreted, channel=channel, force_emergency=force_emergency)

        requester_id = int(payload.get("requester_id") or 1)
        guardian_id = payload.get("guardian_id")
        requester_row = conn.execute("SELECT * FROM users WHERE id = ?", (requester_id,)).fetchone()

        gps_enabled = bool(payload.get("gps_enabled", True))
        req_city_input = payload.get("city")
        req_country = str(payload.get("country") or (requester_row["country"] if requester_row else "India")).strip() or "India"
        req_state = str(payload.get("state") or (requester_row["state"] if requester_row else "")).strip()
        req_district = str(payload.get("district") or (requester_row["district"] if requester_row else "")).strip()
        req_pincode = normalize_pincode(payload.get("pincode") or (requester_row["pincode"] if requester_row else ""))

        if payload.get("lat") is not None and payload.get("lng") is not None:
            lat = float(payload["lat"])
            lng = float(payload["lng"])
            geo = reverse_geocode_coords(lat, lng) if not req_city_input else {}
            city = canonical_city(req_city_input or geo.get("city") or infer_city_from_coords(lat, lng))
            req_state = req_state or geo.get("state", "")
            req_district = req_district or geo.get("district", city)
            req_pincode = req_pincode or geo.get("pincode", "")
            default_area = CITY_PRESETS.get(city, (lat, lng, f"{city} GPS Zone"))[2]
            area_name = str(payload.get("area_name") or geo.get("area_name") or default_area)
        elif req_city_input:
            city = canonical_city(req_city_input)
            geo = forward_geocode_address(
                country=req_country, state=req_state, district=req_district, city=city, pincode=req_pincode
            )
            lat, lng = float(geo["lat"]), float(geo["lng"])
            req_state = req_state or geo["state"]
            req_district = req_district or geo["district"]
            req_pincode = req_pincode or geo["pincode"]
            area_name = str(payload.get("area_name") or geo["area_name"])
        else:
            city = requester_row["city"] if requester_row else "Delhi"
            lat = float(requester_row["lat"]) if requester_row else 28.6280
            lng = float(requester_row["lng"]) if requester_row else 77.2185
            area_name = str(payload.get("area_name") or (requester_row["area_name"] if requester_row else "Connaught Place, Delhi"))

        beneficiary = str(payload.get("beneficiary_name") or (requester_row["name"] if requester_row else "Community Member"))
        now = utc_now()
        cur = conn.execute(
            """
            INSERT INTO help_requests (
                requester_id, guardian_id, beneficiary_name, raw_text, channel, need_type, tasks,
                urgency_level, risk_tier, risk_score, risk_reasons, skills_required,
                language_preference, accessibility_needs, female_helper_preferred, radius_km,
                country, state, district, city, pincode, gps_enabled, lat, lng, area_name, duration_minutes, status, live_share_token,
                ai_confidence, ai_provider, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', '', ?, ?, ?, ?)
            """,
            (
                requester_id,
                guardian_id,
                beneficiary,
                safety_scan.redacted_text,
                channel,
                interpreted.need_type,
                json.dumps(interpreted.tasks),
                risk.urgency_level,
                risk.risk_tier,
                risk.risk_score,
                json.dumps(risk.risk_reasons),
                json.dumps(interpreted.skills_required),
                interpreted.language_preference,
                json.dumps(interpreted.accessibility_needs),
                1 if interpreted.female_helper_preferred else 0,
                interpreted.radius_km,
                req_country,
                req_state,
                req_district,
                city,
                req_pincode,
                1 if gps_enabled else 0,
                lat,
                lng,
                area_name,
                interpreted.duration_minutes,
                interpreted.confidence,
                interpreted.provider,
                now,
                now,
            ),
        )
        request_id = int(cur.lastrowid)
        share_token = SecurityService.generate_share_token(request_id)
        conn.execute("UPDATE help_requests SET live_share_token = ? WHERE id = ?", (share_token, request_id))

        # Rank ONLY Captains inside the requester's GPS radius / local city zone
        candidates = [dict(r) for r in conn.execute("SELECT * FROM users WHERE role IN ('helper', 'responder')").fetchall()]
        req_row = conn.execute("SELECT * FROM help_requests WHERE id = ?", (request_id,)).fetchone()
        req_dict = self.serialize_request(req_row, viewer_role="requester")
        matches = self.matcher.rank_helpers(req_dict, candidates, top_k=5)

        # Immediately send SMS ONLY to matched Captains in that GPS zone
        captain_sms_sent = []
        for match in matches[:3]:
            sms_body = (
                f"HumanNet Duty #{request_id} [{risk.risk_tier} | {city}]: {beneficiary} needs "
                f"{interpreted.need_type.replace('_', ' ')} at {area_name} ({match['distance_km']}km). "
                f"Open Captain Hub to ACCEPT."
            )[:160]
            self._log_sms(
                conn,
                recipient_user_id=match["helper_id"],
                recipient_role="captain",
                recipient_name=match["name"],
                phone_masked=match["phone_masked"],
                raw_sms="NEW_REQUEST_ALERT",
                reply_sms=sms_body,
                request_id=request_id,
            )
            captain_sms_sent.append({
                "captain_id": match["helper_id"],
                "captain": match["name"],
                "city": match.get("city", city),
                "distance_km": match["distance_km"],
                "sms": sms_body,
            })

        conn.commit()

        emergency_alert = None
        if risk.auto_escalate:
            emergency_alert = SecurityService.trigger_sos(
                conn, request_id=request_id, trigger_source=f"ai_red_triage:{channel}", lat=lat, lng=lng
            )
            if matches and bool(payload.get("auto_assign_emergency", True)):
                assign_res = self.assign_helper(conn, request_id, matches[0]["helper_id"])
                if assign_res.get("ok"):
                    req_row = conn.execute("SELECT * FROM help_requests WHERE id = ?", (request_id,)).fetchone()
                    req_dict = self.serialize_request(req_row, viewer_role="requester")
        else:
            req_row = conn.execute("SELECT * FROM help_requests WHERE id = ?", (request_id,)).fetchone()
            req_dict = self.serialize_request(req_row, viewer_role="requester")

        return {
            "ok": True,
            "request": req_dict,
            "ai_interpretation": interpreted.to_dict(),
            "risk_assessment": risk.to_dict(),
            "safety_scan": safety_scan.to_dict(),
            "matches": matches,
            "captain_sms_alerts": captain_sms_sent,
            "emergency_alert": emergency_alert,
        }

    def assign_helper(self, conn: sqlite3.Connection, request_id: int, helper_id: int) -> dict[str, Any]:
        """Assign/Accept a verified Captain, generate 4-digit Start-Help PIN & send SMS to Requester."""
        req = conn.execute("SELECT * FROM help_requests WHERE id = ?", (request_id,)).fetchone()
        helper = conn.execute("SELECT * FROM users WHERE id = ?", (helper_id,)).fetchone()
        if not req or not helper:
            return {"ok": False, "error": "Request or Captain not found", "code": 404}
        if helper["role"] not in ("helper", "responder"):
            return {"ok": False, "error": "Selected user is not a verified Captain/Helper", "code": 400}

        pin_plain, pin_hash = SecurityService.generate_start_pin()
        now = utc_now()
        new_status = "SOS_ESCALATED" if req["risk_tier"] == "RED" and req["status"] == "SOS_ESCALATED" else "PIN_PENDING"
        init_trail = json.dumps([[round(float(helper["lat"]), 6), round(float(helper["lng"]), 6)]])

        conn.execute(
            """
            UPDATE help_requests
            SET assigned_helper_id = ?, start_pin_hash = ?, start_pin_plain = ?,
                pin_attempts = 0, pin_verified = 0, status = ?,
                helper_lat = ?, helper_lng = ?, captain_gps_history = ?,
                last_checkin_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                helper_id, pin_hash, pin_plain, new_status,
                helper["lat"], helper["lng"], init_trail, now, now, request_id,
            ),
        )

        requester = conn.execute("SELECT id, name, phone_masked FROM users WHERE id = ?", (req["requester_id"],)).fetchone()
        requester_sms = (
            f"HumanNet SMS #{request_id}: Captain {helper['name']} ({helper['humannet_code']}) ACCEPTED! "
            f"Your 4-digit Start-Help PIN: {pin_plain}. Share ONLY at doorstep. Relay:{helper['phone_masked']}"
        )[:160]
        if requester:
            self._log_sms(
                conn,
                recipient_user_id=requester["id"],
                recipient_role="requester",
                recipient_name=requester["name"],
                phone_masked=requester["phone_masked"],
                raw_sms="CAPTAIN_ACCEPTED",
                reply_sms=requester_sms,
                request_id=request_id,
            )

        captain_sms = (
            f"HumanNet Duty #{request_id} CONFIRMED for {req['beneficiary_name']} ({req['area_name']}). "
            f"Ask Requester for 4-digit Start-Help PIN on arrival."
        )[:160]
        self._log_sms(
            conn,
            recipient_user_id=helper["id"],
            recipient_role="captain",
            recipient_name=helper["name"],
            phone_masked=helper["phone_masked"],
            raw_sms="DUTY_CONFIRMED",
            reply_sms=captain_sms,
            request_id=request_id,
        )

        conn.commit()

        updated = conn.execute("SELECT * FROM help_requests WHERE id = ?", (request_id,)).fetchone()
        return {
            "ok": True,
            "request": self.serialize_request(updated, viewer_role="requester"),
            "helper": {
                "id": helper["id"],
                "name": helper["name"],
                "humannet_code": helper["humannet_code"],
                "role": helper["role"],
                "phone_masked": helper["phone_masked"],
                "trust_score": helper["trust_score"],
                "verification": SecurityService.compute_verification_tier(dict(helper)),
            },
            "requester_sms_sent": requester_sms,
            "captain_sms_sent": captain_sms,
            "security_note": "Share the 4-digit Start-Help PIN ONLY when the verified Captain arrives in person.",
        }

    def send_message(
        self,
        conn: sqlite3.Connection,
        request_id: int,
        sender_id: int,
        sender_role: str,
        content: str,
    ) -> dict[str, Any]:
        """Send an in-app masked chat message guarded in real time by Safety Guardian AI."""
        req = conn.execute("SELECT * FROM help_requests WHERE id = ?", (request_id,)).fetchone()
        if not req:
            return {"ok": False, "error": "Request not found", "code": 404}

        scan = self.guardian.scan_text(content, allow_personal_contact=False)
        now = utc_now()
        cur = conn.execute(
            """
            INSERT INTO messages (request_id, sender_id, sender_role, content, redacted_content, safety_verdict, safety_flags, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                request_id,
                sender_id,
                sender_role,
                content if scan.verdict != "BLOCKED" else "[REDACTED]",
                scan.redacted_text,
                scan.verdict,
                json.dumps(scan.threat_categories),
                now,
            ),
        )

        if scan.should_alert_admin:
            conn.execute(
                """
                INSERT INTO safety_reports (request_id, reporter_id, reported_user_id, category, description, anonymous, severity, status, created_at)
                VALUES (?, ?, ?, ?, ?, 0, ?, 'OPEN', ?)
                """,
                (
                    request_id,
                    sender_id,
                    sender_id,
                    ",".join(scan.threat_categories),
                    f"Safety Guardian AI flagged message: {scan.explanation}",
                    scan.severity,
                    now,
                ),
            )
        conn.commit()

        return {
            "ok": scan.verdict != "BLOCKED",
            "message_id": cur.lastrowid,
            "display_text": scan.redacted_text,
            "safety_scan": scan.to_dict(),
            "created_at": now,
        }

    def complete_and_rate(
        self,
        conn: sqlite3.Connection,
        request_id: int,
        rater_id: int,
        stars: int,
        safety_rating: int = 5,
        thank_you_note: str = "",
    ) -> dict[str, Any]:
        """Complete a help request, record rating, and dynamically recalculate Captain Trust Score & Karma."""
        req = conn.execute("SELECT * FROM help_requests WHERE id = ?", (request_id,)).fetchone()
        if not req:
            return {"ok": False, "error": "Request not found", "code": 404}
        if not req["assigned_helper_id"]:
            return {"ok": False, "error": "No Captain assigned to this request", "code": 400}

        clamped_stars = max(1, min(5, int(stars)))
        clamped_safety = max(1, min(5, int(safety_rating)))
        helper_id = int(req["assigned_helper_id"])
        now = utc_now()

        conn.execute(
            "UPDATE help_requests SET status = 'COMPLETED', updated_at = ? WHERE id = ?",
            (now, request_id),
        )
        conn.execute(
            """
            INSERT INTO ratings (request_id, rater_id, ratee_id, stars, safety_rating, thank_you_note, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (request_id, rater_id, helper_id, clamped_stars, clamped_safety, thank_you_note.strip(), now),
        )

        helper = conn.execute("SELECT trust_score, completed_requests, karma_points FROM users WHERE id = ?", (helper_id,)).fetchone()
        prev_completed = int(helper["completed_requests"])
        prev_trust = float(helper["trust_score"])
        combined_score = (clamped_stars * 0.6) + (clamped_safety * 0.4)
        new_trust = round(((prev_trust * min(prev_completed, 15)) + combined_score) / (min(prev_completed, 15) + 1), 2)
        karma_bonus = 35 if req["risk_tier"] in ("RED", "ORANGE") else 20

        conn.execute(
            """
            UPDATE users
            SET completed_requests = ?, trust_score = ?, karma_points = karma_points + ?
            WHERE id = ?
            """,
            (prev_completed + 1, new_trust, karma_bonus, helper_id),
        )
        conn.commit()

        return {
            "ok": True,
            "request_id": request_id,
            "status": "COMPLETED",
            "helper_id": helper_id,
            "new_trust_score": new_trust,
            "karma_earned": karma_bonus,
        }
