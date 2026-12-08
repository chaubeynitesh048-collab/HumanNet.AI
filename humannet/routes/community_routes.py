"""Community Resources, Safety Reporting, Offline SMS Gateway, Edge IoT & Authority Admin routes."""

from __future__ import annotations

from flask import jsonify, request

from humannet.ai.matchmaking import haversine_km
from humannet.database import get_db, utc_now
from humannet.routes.shared import api_bp, current_user, login_required, request_service, roles_required, sms_service
from humannet.services.analytics import AnalyticsService
from humannet.services.auth_service import canonical_city
from humannet.services.location_service import bounding_box_coords, validate_location_fields


@api_bp.get("/resources")
@login_required
def list_community_resources():
    """Return Community Resource Map entries filtered by city or GPS area."""
    category = request.args.get("category")
    city = request.args.get("city")
    lat = request.args.get("lat")
    lng = request.args.get("lng")

    conn = get_db()
    query = (
        "SELECT id, name, category, country, state, district, city, pincode, "
        "lat, lng, address, phone, open_24x7, capacity_status FROM community_resources WHERE 1=1"
    )
    params: list[object] = []
    if category:
        query += " AND category = ?"
        params.append(category)
    if city:
        query += " AND city = ?"
        params.append(canonical_city(city))
    elif lat is not None and lng is not None:
        try:
            u_lat, u_lng = float(lat), float(lng)
        except ValueError:
            return jsonify({"ok": False, "error": "Invalid lat/lng parameters"}), 400
        min_lat, max_lat, min_lng, max_lng = bounding_box_coords(u_lat, u_lng, 30.0)
        query += " AND lat BETWEEN ? AND ? AND lng BETWEEN ? AND ?"
        params.extend((min_lat, max_lat, min_lng, max_lng))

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
                "country": r["country"],
                "state": r["state"],
                "district": r["district"],
                "city": r["city"],
                "pincode": r["pincode"],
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
    """Submit an anonymous or attributed safety/fraud report."""
    user = current_user()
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
    """Process an inbound zero-internet SMS command (`HELP`, `SOS`, or `STATUS`)."""
    user = current_user()
    payload = request.get_json(silent=True) or {}
    raw_sms = (payload.get("raw_sms") or "").strip()
    if not raw_sms:
        return jsonify({"ok": False, "error": "raw_sms is required"}), 400
    result = sms_service.process_sms(
        get_db(),
        sender_phone=str(payload.get("sender_phone") or user["phone_raw"]),
        raw_sms=raw_sms,
        lat=float(payload.get("lat") if payload.get("lat") is not None else user["lat"]),
        lng=float(payload.get("lng") if payload.get("lng") is not None else user["lng"]),
        requester_id=user["id"],
    )
    return jsonify(result)


@api_bp.get("/sms/logs")
@login_required
def list_sms_logs():
    """Return recent SMS notifications scoped to the current user (or all for Admin)."""
    user = current_user()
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
    """Trigger a hardware SOS / Home Care Hub / Solar Kiosk emergency event."""
    user = current_user()
    payload = request.get_json(silent=True) or {}
    ok_loc, loc_err = validate_location_fields(payload, require_full=False)
    if not ok_loc:
        return jsonify({"ok": False, "error": loc_err}), 400

    device_type = str(payload.get("device_type") or "home_care_hub")
    device_messages = {
        "sos_band": "SOS Band emergency button pressed! Elderly solo resident needs immediate help.",
        "home_care_hub": "Home Care Hub Fall Detection Alert: 70 saal ki dadi fell in living room, inactivity detected!",
        "community_kiosk": "Solar Help Kiosk SOS trigger: Medical first-aid and ambulance needed nearby.",
    }
    raw_text = str(payload.get("raw_text") or device_messages.get(device_type, device_messages["home_care_hub"]))
    result = request_service.create_request(
        get_db(),
        {
            "requester_id": user["id"],
            "guardian_id": user["id"],
            "beneficiary_name": payload.get("beneficiary_name", f"{user['name']} (SOS Band #HN-09)"),
            "raw_text": raw_text,
            "channel": "iot_band" if device_type != "community_kiosk" else "kiosk",
            "country": payload.get("country", user["country"]),
            "state": payload.get("state", user["state"]),
            "district": payload.get("district", user["district"]),
            "city": payload.get("city", user["city"]),
            "pincode": payload.get("pincode", user["pincode"]),
            "lat": float(payload["lat"]) if payload.get("lat") is not None else float(user["lat"]),
            "lng": float(payload["lng"]) if payload.get("lng") is not None else float(user["lng"]),
            "area_name": payload.get("area_name", user["area_name"]),
            "force_emergency": True,
            "auto_assign_emergency": True,
        },
    )
    return jsonify(result), (201 if result.get("ok") else 400)


@api_bp.get("/admin/overview")
@roles_required("community_admin")
def admin_overview():
    """Return Municipal / Authority analytics overview and open safety report queue."""
    return jsonify({"ok": True, **AnalyticsService.get_authority_overview(get_db())})


@api_bp.patch("/admin/reports/<int:report_id>")
@roles_required("community_admin")
def update_report_status(report_id: int):
    """Update status of a safety/fraud report (OPEN, REVIEWING, RESOLVED)."""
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
