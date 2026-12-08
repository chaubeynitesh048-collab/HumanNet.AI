"""Offline/SMS & IVR Gateway Simulator for zero-internet accessibility."""

from __future__ import annotations

import sqlite3
from typing import Any

from humannet.database import utc_now
from humannet.services.request_service import RequestService


class SMSGatewayService:
    """Processes low-bandwidth SMS commands like 'HELP ...' or 'SOS ...' into live dispatches."""

    def __init__(self, request_service: RequestService | None = None) -> None:
        self.request_service = request_service or RequestService()

    def process_sms(
        self,
        conn: sqlite3.Connection,
        sender_phone: str,
        raw_sms: str,
        lat: float = 28.6280,
        lng: float = 77.2185,
        requester_id: int = 1,
    ) -> dict[str, Any]:
        clean_sms = (raw_sms or "").strip()
        digits = "".join(ch for ch in sender_phone if ch.isdigit())
        masked_phone = f"+91-XXXX-{digits[-4:] if len(digits) >= 4 else '0000'}"
        now = utc_now()

        upper = clean_sms.upper()
        if upper.startswith("STATUS"):
            parts = clean_sms.split()
            if len(parts) >= 2 and parts[1].isdigit():
                req = conn.execute("SELECT id, status, risk_tier, start_pin_plain FROM help_requests WHERE id = ?", (int(parts[1]),)).fetchone()
                if req:
                    reply = f"HumanNet #{req['id']}: {req['status']} ({req['risk_tier']}). PIN:{req['start_pin_plain'] or 'WAIT'}"
                else:
                    reply = f"HumanNet: Request #{parts[1]} not found."
                conn.execute(
                    """
                    INSERT INTO sms_logs (direction, recipient_user_id, recipient_role, recipient_name, sender_phone_masked, raw_sms, reply_sms, request_id, created_at)
                    VALUES ('INBOUND', ?, 'requester', 'SMS User', ?, ?, ?, NULL, ?)
                    """,
                    (requester_id, masked_phone, clean_sms, reply, now),
                )
                conn.commit()
                return {"ok": True, "reply_sms": reply, "sender_phone_masked": masked_phone}

        force_emergency = upper.startswith("SOS")
        body_text = clean_sms[4:].strip() if upper.startswith("HELP ") else clean_sms
        result = self.request_service.create_request(
            conn,
            {
                "requester_id": requester_id,
                "raw_text": body_text or "Emergency SOS via Offline SMS",
                "channel": "sms",
                "lat": lat,
                "lng": lng,
                "area_name": "Offline SMS Sector (CP Zone)",
                "force_emergency": force_emergency,
                "auto_assign_emergency": True,
            },
        )

        if not result.get("ok"):
            reply = f"HumanNet Blocked: {result.get('error', 'Unsafe content')[:110]}"
            conn.execute(
                """
                INSERT INTO sms_logs (direction, recipient_user_id, recipient_role, recipient_name, sender_phone_masked, raw_sms, reply_sms, request_id, created_at)
                VALUES ('INBOUND', ?, 'requester', 'SMS User', ?, ?, ?, NULL, ?)
                """,
                (requester_id, masked_phone, clean_sms, reply, now),
            )
            conn.commit()
            return {"ok": False, "reply_sms": reply, "sender_phone_masked": masked_phone}

        req = result["request"]
        matches = result.get("matches", [])
        if matches and not req.get("assigned_helper_id"):
            assign = self.request_service.assign_helper(conn, req["id"], matches[0]["helper_id"])
            if assign.get("ok"):
                req = assign["request"]

        if matches:
            top = matches[0]
            pin = req.get("start_pin") or "WAIT"
            reply = (
                f"HN#{req['id']} [{req['risk_tier']}] Captain:{top['name'].split()[0]} "
                f"ETA:{top['eta_minutes']}m Relay:{top['phone_masked']} PIN:{pin}"
            )[:160]
        else:
            reply = f"HN#{req['id']} [{req['risk_tier']}] logged. Searching nearby Captains. Call 112 if critical."[:160]

        conn.execute(
            """
            INSERT INTO sms_logs (direction, recipient_user_id, recipient_role, recipient_name, sender_phone_masked, raw_sms, reply_sms, request_id, created_at)
            VALUES ('INBOUND', ?, 'requester', 'SMS User', ?, ?, ?, ?, ?)
            """,
            (requester_id, masked_phone, clean_sms, reply, req["id"], now),
        )
        conn.commit()

        return {
            "ok": True,
            "request_id": req["id"],
            "risk_tier": req["risk_tier"],
            "reply_sms": reply,
            "sender_phone_masked": masked_phone,
        }
