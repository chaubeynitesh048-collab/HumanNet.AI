"""Fast, accurate, context-aware multilingual AI Help Assistant for HumanNet.AI."""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from humannet.ai.llm_client import call_optional_llm
from humannet.ai.matchmaking import haversine_km
from humannet.database import parse_json_field
from humannet.services.location_service import bounding_box_coords, is_in_same_area

_SECURITY_QUERY_RE = re.compile(r"\b(?:pin|otp|scam|fraud|safe|security|verify|doorstep)\b")


class HumanNetAssistantAI:
    """Instant hybrid AI assistant combining live area telemetry, first-aid protocols, and optional LLM."""

    @staticmethod
    def _is_hinglish(text: str) -> bool:
        lower = text.lower()
        markers = (
            "kya", "kaise", "hai", "hain", "mera", "meri", "mere", "kitne", "kaha",
            "kahan", "madad", "batao", "karo", "chahiye", "nahi", "nhi", "kab", "kaun",
            "ghar", "paas", "dawai", "police", "hospital", "bhai", "dost", "aap",
        )
        return any(f" {m} " in f" {lower} " for m in markers)

    def _area_snapshot(self, conn: sqlite3.Connection, user: dict[str, Any]) -> dict[str, Any]:
        """Gather real-time Captains, nearby resources, and latest mission for the signed-in user."""
        u_lat = float(user.get("lat", 28.6139))
        u_lng = float(user.get("lng", 77.2090))
        min_lat, max_lat, min_lng, max_lng = bounding_box_coords(u_lat, u_lng, 30.0)
        user_city = str(user.get("city") or "").strip()

        helpers_rows = conn.execute(
            """
            SELECT id, name, humannet_code, role, city, district, state, pincode, area_name,
                   lat, lng, is_available, skills, trust_score
            FROM users
            WHERE role IN ('helper', 'responder')
              AND ((lat BETWEEN ? AND ? AND lng BETWEEN ? AND ?) OR city = ?)
            """,
            (min_lat, max_lat, min_lng, max_lng, user_city),
        ).fetchall()

        area_captains: list[dict[str, Any]] = []
        for h in helpers_rows:
            hd = dict(h)
            if is_in_same_area(user, hd, max_radius_km=25.0):
                dist = round(haversine_km(u_lat, u_lng, float(hd["lat"]), float(hd["lng"])), 2)
                area_captains.append({
                    "name": hd["name"],
                    "code": hd["humannet_code"],
                    "distance_km": dist,
                    "is_available": bool(hd["is_available"]),
                    "skills": parse_json_field(hd["skills"]),
                    "trust_score": hd["trust_score"],
                })
        area_captains.sort(key=lambda x: (not x["is_available"], x["distance_km"]))

        res_rows = conn.execute(
            """
            SELECT name, category, phone, address, city, lat, lng
            FROM community_resources
            WHERE (lat BETWEEN ? AND ? AND lng BETWEEN ? AND ?) OR LOWER(city) = LOWER(?)
            """,
            (min_lat, max_lat, min_lng, max_lng, user_city),
        ).fetchall()
        nearby_resources: list[dict[str, Any]] = []
        for r in res_rows:
            dist = round(haversine_km(u_lat, u_lng, float(r["lat"]), float(r["lng"])), 2)
            if dist <= 30.0 or (r["city"].lower() == user_city.lower()):
                nearby_resources.append({
                    "name": r["name"],
                    "category": r["category"],
                    "phone": r["phone"],
                    "address": r["address"],
                    "distance_km": dist,
                })
        nearby_resources.sort(key=lambda x: x["distance_km"])

        latest_req = None
        if user.get("role") in ("helper", "responder"):
            r_row = conn.execute(
                "SELECT id, status, need_type, risk_tier, area_name FROM help_requests WHERE assigned_helper_id = ? ORDER BY id DESC LIMIT 1",
                (user["id"],),
            ).fetchone()
            if r_row:
                latest_req = dict(r_row)
        else:
            r_row = conn.execute(
                "SELECT id, status, need_type, risk_tier, area_name, start_pin_plain, pin_verified FROM help_requests "
                "WHERE requester_id = ? OR guardian_id = ? ORDER BY id DESC LIMIT 1",
                (user["id"], user["id"]),
            ).fetchone()
            if r_row:
                latest_req = dict(r_row)

        return {
            "captains": area_captains,
            "resources": nearby_resources,
            "latest_request": latest_req,
        }

    def _try_llm_reply(self, query: str, user: dict[str, Any], snapshot: dict[str, Any]) -> str | None:
        """Optional fast LLM enrichment if Gemini/OpenAI key is configured."""
        system_ctx = (
            "You are HumanNet.AI Assistant — fast, accurate, safety-first. "
            f"User: {user.get('name')} ({user.get('role')}), Location: {user.get('city')}, "
            f"{user.get('district')}, {user.get('state')} {user.get('pincode')}. "
            f"Area Captains available: {len([c for c in snapshot['captains'] if c['is_available']])}. "
            "Never ask for OTP/PIN/money. Reply concisely in the user's language (English or Hinglish)."
        )
        res = call_optional_llm(query, system_prompt=system_ctx, temperature=0.2, max_tokens=220, timeout=4.0)
        return res[0] if res else None

    @staticmethod
    def _reply_first_aid(lower: str) -> dict[str, Any]:
        if any(k in lower for k in ("chest", "heart", "breath", "cpr", "unconscious", "behosh")):
            reply = (
                "CRITICAL EMERGENCY STEPS:\n"
                "1. Call 112 / 108 immediately & press the red SOS button in HumanNet.\n"
                "2. Keep the person lying flat or in recovery position; loosen tight clothing.\n"
                "3. If unresponsive & not breathing, start Chest Compressions (100-120/min, center of chest).\n"
                "4. Do NOT give water or food to an unconscious person."
            )
        elif any(k in lower for k in ("bleed", "khoon", "cut", "fracture", "fall", "gir")):
            reply = (
                "FALL / INJURY FIRST-AID:\n"
                "1. Press the Red SOS button or submit a Medical Support request so nearby verified Captains are alerted.\n"
                "2. For bleeding: apply firm, direct pressure using a clean cloth.\n"
                "3. If suspected head/neck/spine injury after a fall, do NOT move the person unnecessarily.\n"
                "4. Keep them warm and monitor breathing until Captain / 108 ambulance arrives."
            )
        else:
            reply = (
                "FIRST-AID QUICK GUIDE:\n"
                "• Burns: Cool under running water for 10-20 mins (no ice/toothpaste).\n"
                "• Choking: Perform 5 back blows + 5 abdominal thrusts (Heimlich).\n"
                "• Fainting: Lay flat, elevate legs slightly, ensure fresh air.\n"
                "• Always trigger HumanNet SOS or dial 112 / 108 for urgent medical responders."
            )
        return {
            "ok": True,
            "reply": reply,
            "intent": "emergency_first_aid",
            "provider": "HumanNet-Fast-Safety-AI",
            "suggestions": ["Trigger SOS Help", "Nearest Hospital", "Area Captains"],
        }

    @staticmethod
    def _reply_captains(
        city: str,
        loc_str: str,
        captains: list[dict[str, Any]],
        online_caps: list[dict[str, Any]],
        hinglish: bool,
    ) -> dict[str, Any]:
        if online_caps:
            top_list = "; ".join(f"{c['name']} ({c['code']}, {c['distance_km']} km, ★{c['trust_score']})" for c in online_caps[:3])
            reply = (
                f"{city} ({loc_str}) me abhi {len(online_caps)} verified Captain(s) active hain (total {len(captains)} in area): {top_list}. "
                "Sirf aapke area ke hi Captains ko aapki request aur SMS alert dikhega."
                if hinglish
                else f"There are {len(online_caps)} active verified Captain(s) in your area ({loc_str}): {top_list}. Only Captains inside your local area receive your alerts."
            )
        else:
            reply = (
                f"Abhi {loc_str} ke andar koi active Captain available nahi mila. Aap 'Become Captain' se area Captain onboard kar sakte hain ya GPS ON karke apna exact zone update karein."
                if hinglish
                else f"No active Captains are currently registered in {loc_str}. Turn ON GPS to update your exact zone or onboard a local Captain in your district/pincode."
            )
        return {
            "ok": True,
            "reply": reply,
            "intent": "area_captains",
            "provider": "HumanNet-Live-Area-AI",
            "suggestions": ["Create Help Request", "How 4-digit PIN works?", "Check my GPS location"],
        }

    @staticmethod
    def _reply_resources(city: str, loc_str: str, resources: list[dict[str, Any]]) -> dict[str, Any]:
        if resources:
            top_r = "; ".join(f"{r['name']} [{r['category']}] ({r['distance_km']} km, Ph: {r['phone']})" for r in resources[:3])
            reply = f"Nearest verified hubs near {city}: {top_r}. Open 'Map, SMS & IoT' tab to view pins on the street map."
        else:
            reply = f"No pre-seeded hubs found within 30 km of {loc_str}. For immediate emergency dial 112 (Police/Medical) or 108 (Ambulance)."
        return {
            "ok": True,
            "reply": reply,
            "intent": "nearby_resources",
            "provider": "HumanNet-Live-Area-AI",
            "suggestions": ["Area Captains", "Emergency First-Aid", "How SOS works?"],
        }

    @staticmethod
    def _reply_security(user: dict[str, Any], latest: dict[str, Any] | None) -> dict[str, Any]:
        pin_note = ""
        if latest and user.get("role") not in ("helper", "responder"):
            pin_val = latest.get("start_pin_plain") or "Pending Captain Accept"
            pin_note = f" Your latest Request #{latest['id']} ({latest['status']}) Start-Help PIN is: {pin_val}."
        reply = (
            "Doorstep 4-Digit PIN & Security Rules:\n"
            "1. When a Captain accepts your request, you get a secret 4-digit PIN via SMS (hidden from the Captain).\n"
            "2. Share that PIN ONLY in person at your doorstep so the Captain can start active help.\n"
            "3. Never share OTPs, passwords, or advance UPI/cash — Safety Guardian AI automatically blocks scams & masks phone numbers."
            + pin_note
        )
        return {
            "ok": True,
            "reply": reply,
            "intent": "pin_and_security",
            "provider": "HumanNet-Field-Shield-AI",
            "suggestions": ["Area Captains", "How to request help?", "Check my GPS location"],
        }

    def answer(self, conn: sqlite3.Connection, user: dict[str, Any], query: str) -> dict[str, Any]:
        """Return a fast, accurate, context-aware reply and suggested follow-up chips."""
        q = (query or "").strip()
        if not q:
            return {"ok": False, "error": "Please enter a question for the AI Assistant."}

        lower = q.lower()
        hinglish = self._is_hinglish(q)
        snap = self._area_snapshot(conn, user)
        captains = snap["captains"]
        online_caps = [c for c in captains if c["is_available"]]
        resources = snap["resources"]
        latest = snap["latest_request"]

        city = user.get("city") or "your area"
        loc_str = ", ".join(p for p in (city, user.get("district") or "", user.get("state") or "", user.get("pincode") or "") if p)

        if any(k in lower for k in ("chest pain", "heart", "breath", "unconscious", "behosh", "cpr", "bleed", "khoon", "burn", "choking", "fall", "gir ", "fracture", "first aid", "first-aid")):
            return self._reply_first_aid(lower)

        if any(k in lower for k in ("captain", "helper", "responder", "kitne", "available", "nearby", "area me", "paas")):
            return self._reply_captains(city, loc_str, captains, online_caps, hinglish)

        if any(k in lower for k in ("hospital", "clinic", "police", "pharmacy", "dawai", "blood", "shelter", "kiosk", "resource")):
            return self._reply_resources(city, loc_str, resources)

        if _SECURITY_QUERY_RE.search(lower):
            return self._reply_security(user, latest)

        if any(k in lower for k in ("gps", "location", "city", "district", "state", "pincode", "map", "track")):
            gps_state = "ON (Live Tracking)" if user.get("gps_enabled") else "OFF"
            reply = (
                f"Current Locked Location: {loc_str} | Coordinates: {float(user['lat']):.4f}, {float(user['lng']):.4f} | GPS: {gps_state}.\n"
                "• Top bar ke 'GPS ON' button ko dabate hi device ka real GPS start ho jata hai aur map par aapki exact location specific blue pin se dikhti hai.\n"
                "• Agar aap dusre city/area me jaate hain, GPS automatically aapki city, district, pincode aur area Captains update kar dega!"
            )
            return {
                "ok": True,
                "reply": reply,
                "intent": "gps_and_location",
                "provider": "HumanNet-Geo-AI",
                "suggestions": ["Area Captains", "Nearest Hospital", "How 4-digit PIN works?"],
            }

        if any(k in lower for k in ("request", "help", "madad", "kaise", "how", "sms", "offline", "create", "status")):
            req_status = f" Your latest request #{latest['id']} is currently {latest['status']}." if latest else ""
            reply = (
                "How to get help fast on HumanNet.AI:\n"
                "1. Ensure GPS is ON so your exact area is locked.\n"
                "2. Go to 'Request & Match', describe your need (Hindi/Hinglish/English or Mic Voice), and submit.\n"
                "3. Only verified Captains in your area get SMS alerts; once accepted, check 'Live GPS & PIN' to track them and verify the 4-digit doorstep PIN.\n"
                "4. No internet? Use Offline SMS mode (`HELP ...` or `SOS ...` to 56767)."
                + req_status
            )
            return {
                "ok": True,
                "reply": reply,
                "intent": "workflow_help",
                "provider": "HumanNet-Guide-AI",
                "suggestions": ["Area Captains", "How 4-digit PIN works?", "First-aid tips"],
            }

        llm_reply = self._try_llm_reply(q, user, snap)
        if llm_reply:
            return {
                "ok": True,
                "reply": llm_reply,
                "intent": "llm_assisted",
                "provider": "HumanNet-Hybrid-LLM",
                "suggestions": ["Area Captains", "Nearest Hospital", "How 4-digit PIN works?"],
            }

        return {
            "ok": True,
            "reply": (
                f"Namaste {user.get('name', 'Friend')}! Main HumanNet AI Assistant hoon ({city} zone). "
                f"Aapke area me abhi {len(online_caps)} active Captain(s) aur {len(resources)} nearby hub(s) hain. "
                "Mujhse pooch sakte hain: 'Mere area me kitne Captains hain?', 'Nearest hospital/police', '4-digit PIN kaise kaam karta hai?', ya 'First-aid help'."
                if hinglish
                else f"Hello {user.get('name', 'there')}! I am your HumanNet AI Assistant for {loc_str}. "
                f"You currently have {len(online_caps)} active Captain(s) and {len(resources)} nearby community hub(s). "
                "Ask me about local Captains, nearest hospitals/police, GPS tracking, 4-digit PIN safety, or emergency first-aid!"
            ),
            "intent": "general_help",
            "provider": "HumanNet-Fast-AI",
            "suggestions": ["Area Captains", "Nearest Hospital", "How 4-digit PIN works?", "First-aid tips"],
        }
