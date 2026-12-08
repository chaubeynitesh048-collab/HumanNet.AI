"""Help Request Lifecycle, Matchmaking, Doorstep PIN, Live GPS Trip, SOS & Masked Chat routes."""

from __future__ import annotations

from flask import jsonify, request

from humannet.ai.matchmaking import haversine_km
from humannet.database import get_db, parse_json_field
from humannet.routes.shared import (
    api_bp,
    current_user,
    guardian,
    interpreter,
    json_result,
    login_required,
    matcher,
    parse_safe_int,
    request_service,
    require_request_access,
    risk_ai,
    roles_required,
)
from humannet.services.location_service import bounding_box_coords, validate_location_fields
from humannet.services.request_service import fetch_local_helper_candidates
from humannet.services.security import SecurityService


@api_bp.post("/requests/analyze")
@login_required
def analyze_preview():
    """Analyze request text with Safety Guardian, Need Interpreter, and Risk Triage AI."""
    payload = request.get_json(silent=True) or {}
    text = (payload.get("raw_text") or "").strip()
    if not text:
        return jsonify({"ok": False, "error": "raw_text is required"}), 400

    safety_scan = guardian.scan_text(text)
    interpreted = interpreter.interpret(
        text,
        need_type=payload.get("need_type"),
        urgency_hint=payload.get("urgency_hint"),
        radius_km=payload.get("radius_km"),
        female_helper_preferred=payload.get("female_helper_preferred", False),
    )
    risk = risk_ai.assess(text, interpreted, channel=payload.get("channel", "web"))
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
    user = current_user()
    conn = get_db()
    role = user["role"]

    if role == "community_admin":
        rows = conn.execute("SELECT * FROM help_requests ORDER BY id DESC").fetchall()
    elif role in ("helper", "responder"):
        u_lat, u_lng = float(user["lat"]), float(user["lng"])
        min_lat, max_lat, min_lng, max_lng = bounding_box_coords(u_lat, u_lng, 18.0)
        candidate_rows = conn.execute(
            """
            SELECT * FROM help_requests
            WHERE assigned_helper_id = ?
               OR (status = 'OPEN' AND lat BETWEEN ? AND ? AND lng BETWEEN ? AND ?)
            ORDER BY id DESC
            """,
            (user["id"], min_lat, max_lat, min_lng, max_lng),
        ).fetchall()
        rows = [
            r
            for r in candidate_rows
            if r["assigned_helper_id"] == user["id"]
            or haversine_km(u_lat, u_lng, float(r["lat"]), float(r["lng"])) <= 18.0
        ]
    else:
        rows = conn.execute(
            "SELECT * FROM help_requests WHERE requester_id = ? OR guardian_id = ? ORDER BY id DESC",
            (user["id"], user["id"]),
        ).fetchall()

    return jsonify({
        "ok": True,
        "requests": [request_service.serialize_request(r, viewer_role=role) for r in rows],
    })


@api_bp.get("/requests/<int:request_id>")
@login_required
def get_request_detail(request_id: int):
    """Return full request detail, local area matches, assigned Captain, and SOS alerts."""
    user = current_user()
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

    req_data = request_service.serialize_request(row, viewer_role=role)
    search_radius = max(float(req_data.get("radius_km", 6.0)), 8.0 if req_data.get("risk_tier") == "RED" else 5.0)
    candidates = fetch_local_helper_candidates(conn, float(row["lat"]), float(row["lng"]), search_radius)
    matches = matcher.rank_helpers(req_data, candidates, top_k=5)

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
    """Create a help request, run AI triage/matchmaking, and dispatch local Captain SMS alerts."""
    user = current_user()
    payload = request.get_json(silent=True) or {}
    ok_loc, loc_err = validate_location_fields(payload, require_full=False)
    if not ok_loc:
        return jsonify({"ok": False, "error": loc_err}), 400
    payload["requester_id"] = user["id"]
    if user["role"] == "family_guardian" and not payload.get("guardian_id"):
        payload["guardian_id"] = user["id"]
    result = request_service.create_request(get_db(), payload)
    return json_result(result, ok_code=201)


@api_bp.post("/requests/<int:request_id>/assign")
@roles_required("requester", "family_guardian", "community_admin")
def assign_helper(request_id: int):
    """Assign a Captain to a request and generate the secret 4-digit Start-Help PIN."""
    user = current_user()
    payload = request.get_json(silent=True) or {}
    helper_id = payload.get("helper_id")
    if not helper_id:
        return jsonify({"ok": False, "error": "helper_id is required"}), 400
    try:
        helper_id_int = int(helper_id)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "helper_id must be a valid integer"}), 400

    conn = get_db()
    _, err = require_request_access(conn, request_id, user, requester_only=True)
    if err:
        return err

    result = request_service.assign_helper(conn, request_id, helper_id_int)
    return json_result(result)


@api_bp.post("/requests/<int:request_id>/accept")
@roles_required("helper", "responder")
def captain_accept_request(request_id: int):
    """Allow an authenticated Captain to accept an open request (hiding Start-PIN)."""
    captain = current_user()
    conn = get_db()
    req_row = conn.execute("SELECT assigned_helper_id FROM help_requests WHERE id = ?", (request_id,)).fetchone()
    if not req_row:
        return jsonify({"ok": False, "error": "Request not found"}), 404
    if req_row["assigned_helper_id"] and req_row["assigned_helper_id"] != captain["id"]:
        return jsonify({"ok": False, "error": "Request already accepted by another Captain"}), 409

    result = request_service.assign_helper(conn, request_id, captain["id"])
    if result.get("ok"):
        result["request"].pop("start_pin", None)
    return json_result(result)


@api_bp.post("/requests/<int:request_id>/verify-pin")
@roles_required("helper", "responder")
def verify_start_pin(request_id: int):
    """Verify the 4-digit doorstep Start-Help PIN submitted by the assigned Captain."""
    captain = current_user()
    payload = request.get_json(silent=True) or {}
    pin = str(payload.get("pin") or "")
    result = SecurityService.verify_start_pin(get_db(), request_id, captain["id"], pin)
    return json_result(result)


@api_bp.post("/requests/<int:request_id>/live-trip")
@login_required
def update_live_trip(request_id: int):
    """Update Captain live GPS breadcrumb coordinates and compute remaining distance/ETA."""
    user = current_user()
    payload = request.get_json(silent=True) or {}
    if payload.get("lat") is None or payload.get("lng") is None:
        return jsonify({"ok": False, "error": "lat and lng are required"}), 400
    ok_loc, loc_err = validate_location_fields(payload, require_full=False)
    if not ok_loc:
        return jsonify({"ok": False, "error": loc_err}), 400

    conn = get_db()
    _, err = require_request_access(conn, request_id, user)
    if err:
        return err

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
    """Trigger Red SOS panic escalation for an active mission."""
    user = current_user()
    payload = request.get_json(silent=True) or {}
    if payload.get("lat") is not None or payload.get("lng") is not None:
        ok_loc, loc_err = validate_location_fields(payload, require_full=False)
        if not ok_loc:
            return jsonify({"ok": False, "error": loc_err}), 400

    conn = get_db()
    _, err = require_request_access(conn, request_id, user)
    if err:
        return err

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
    """De-escalate an active SOS alert (Requester, Family Guardian, or Admin only)."""
    user = current_user()
    conn = get_db()
    _, err = require_request_access(
        conn,
        request_id,
        user,
        requester_only=True,
        error_message="Only the Requester, Family Guardian, or Admin can resolve SOS.",
    )
    if err:
        return err
    return jsonify(SecurityService.resolve_sos(conn, request_id))


@api_bp.get("/requests/<int:request_id>/messages")
@login_required
def list_messages(request_id: int):
    """List Safety-Guardian-scanned masked chat messages for a request."""
    user = current_user()
    conn = get_db()
    _, err = require_request_access(conn, request_id, user)
    if err:
        return err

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
    """Post an in-app chat message filtered in real time by Safety Guardian AI."""
    user = current_user()
    payload = request.get_json(silent=True) or {}
    content = (payload.get("content") or "").strip()
    if not content:
        return jsonify({"ok": False, "error": "Message content cannot be empty"}), 400

    conn = get_db()
    _, err = require_request_access(conn, request_id, user)
    if err:
        return err

    result = request_service.send_message(
        conn,
        request_id=request_id,
        sender_id=user["id"],
        sender_role=user["role"],
        content=content,
    )
    return json_result(result, ok_code=201, err_code=422)


@api_bp.post("/requests/<int:request_id>/complete")
@roles_required("requester", "family_guardian", "community_admin")
def complete_request(request_id: int):
    """Complete a help request and update the assigned Captain's trust score and Karma."""
    user = current_user()
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    _, err = require_request_access(conn, request_id, user, requester_only=True)
    if err:
        return err

    result = request_service.complete_and_rate(
        conn,
        request_id=request_id,
        rater_id=user["id"],
        stars=parse_safe_int(payload.get("stars"), 5),
        safety_rating=parse_safe_int(payload.get("safety_rating"), 5),
        thank_you_note=str(payload.get("thank_you_note") or ""),
    )
    return json_result(result)
