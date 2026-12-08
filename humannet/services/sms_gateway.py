"""Offline/SMS & IVR Gateway Simulator for zero-internet accessibility."""

from __future__ import annotations

import sqlite3
from typing import Any

from humannet.database import log_sms, utc_now
from humannet.services.auth_service import mask_phone
from humannet.services.request_service import RequestService


class SMSGatewayService:
    """Processes low-bandwidth SMS commands like 'HELP ...' or 'SOS ...' into live dispatches."""

    def __init__(self, request_service: RequestService | None = None) -> None:
        self.request_service = request_service or RequestService()

    @staticmethod
    def _handle_status_sms(
        conn: sqlite3.Connection,
        clean_sms: str,
        masked_phone: str,
        requester_id: int,
        now: str,
    ) -> dict[str, Any] | None:
        parts = clean_sms.split()
        if len(parts) < 2 or not parts[1].isdigit():
            return None
        req = conn.execute(
            "SELECT id, status, risk_tier, start_pin_plain FROM help_requests WHERE id = ?",
            (int(parts[1]),),
        ).fetchone()
        reply = (
            f"HumanNet #{req['id']}: {req['status']} ({req['risk_tier']}). PIN:{req['start_pin_plain'] or 'WAIT'}"
            if req
            else f"HumanNet: Request #{parts[1]} not found."
        )
        log_sms(
            conn,
            direction="INBOUND",
            recipient_user_id=requester_id,
            recipient_role="requester",
            recipient_name="SMS User",
            sender_phone_masked=masked_phone,
            raw_sms=clean_sms,
            reply_sms=reply,
            request_id=None,
            created_at=now,
        )
        conn.commit()
        return {"ok": True, "reply_sms": reply, "sender_phone_masked": masked_phone}

    def process_sms(
        self,
        conn: sqlite3.Connection,
        sender_phone: str,
        raw_sms: str,
        lat: float = 28.6280,
        lng: float = 77.2185,
        requester_id: int = 1,
    ) -> dict[str, Any]:
        """Parse and execute an inbound SMS command (`HELP`, `SOS`, or `STATUS <id>`)."""
        clean_sms = (raw_sms or "").strip()
        masked_phone = mask_phone(sender_phone)
        now = utc_now()
        upper = clean_sms.upper()

        if upper.startswith("STATUS"):
            status_res = self._handle_status_sms(conn, clean_sms, masked_phone, requester_id, now)
            if status_res is not None:
                return status_res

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
            log_sms(
                conn,
                direction="INBOUND",
                recipient_user_id=requester_id,
                recipient_role="requester",
                recipient_name="SMS User",
                sender_phone_masked=masked_phone,
                raw_sms=clean_sms,
                reply_sms=reply,
                request_id=None,
                created_at=now,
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
            reply = (
                f"HN#{req['id']} [{req['risk_tier']}] Captain:{top['name'].split()[0]} "
                f"ETA:{top['eta_minutes']}m Relay:{top['phone_masked']} PIN:{req.get('start_pin') or 'WAIT'}"
            )[:160]
        else:
            reply = f"HN#{req['id']} [{req['risk_tier']}] logged. Searching nearby Captains. Call 112 if critical."[:160]

        log_sms(
            conn,
            direction="INBOUND",
            recipient_user_id=requester_id,
            recipient_role="requester",
            recipient_name="SMS User",
            sender_phone_masked=masked_phone,
            raw_sms=clean_sms,
            reply_sms=reply,
            request_id=req["id"],
            created_at=now,
        )
        conn.commit()

        return {
            "ok": True,
            "request_id": req["id"],
            "risk_tier": req["risk_tier"],
            "reply_sms": reply,
            "sender_phone_masked": masked_phone,
        }
