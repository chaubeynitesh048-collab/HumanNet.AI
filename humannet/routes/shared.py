"""Shared API blueprint, singletons, per-request user caching, and RBAC/validation helpers."""

from __future__ import annotations

import sqlite3
from functools import wraps
from typing import Any, Callable
from flask import Blueprint, g, jsonify, session

from humannet.ai import HumanNetAssistantAI, MatchmakingAI, NeedInterpreterAI, RiskUrgencyAI, SafetyGuardianAI
from humannet.database import get_db
from humannet.services.request_service import RequestService
from humannet.services.sms_gateway import SMSGatewayService

api_bp = Blueprint("api", __name__, url_prefix="/api")

interpreter = NeedInterpreterAI()
risk_ai = RiskUrgencyAI()
matcher = MatchmakingAI()
guardian = SafetyGuardianAI()
assistant = HumanNetAssistantAI()
request_service = RequestService(
    interpreter=interpreter,
    risk_ai=risk_ai,
    matcher=matcher,
    guardian=guardian,
)
sms_service = SMSGatewayService(request_service)


def current_user() -> sqlite3.Row | None:
    """Return the signed-in user row cached on `flask.g` for the current request."""
    if hasattr(g, "_cached_user_loaded"):
        return g._cached_user
    uid = session.get("user_id")
    if not uid:
        g._cached_user = None
        g._cached_user_loaded = True
        return None
    row = get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    g._cached_user = row
    g._cached_user_loaded = True
    return row


def login_required(fn: Callable) -> Callable:
    """Ensure the request has a valid authenticated user session."""

    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any):
        """Enforce authenticated session before executing route handler."""
        if not current_user():
            return jsonify({"ok": False, "error": "Authentication required. Please sign in first."}), 401
        return fn(*args, **kwargs)

    return wrapper


def roles_required(*allowed_roles: str) -> Callable:
    """Restrict endpoint access to one of the specified authenticated roles."""

    def decorator(fn: Callable) -> Callable:
        """Bind allowed role guard around endpoint handler."""
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any):
            """Enforce authentication and role authorization before executing handler."""
            user = current_user()
            if not user:
                return jsonify({"ok": False, "error": "Authentication required. Please sign in first."}), 401
            if user["role"] not in allowed_roles:
                return jsonify({"ok": False, "error": "Access denied: locked to authorized role only."}), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def json_result(result: dict[str, Any], *, ok_code: int = 200, err_code: int = 400):
    """Serialize a service dictionary into a Flask JSON response without mutating caller state."""
    payload = dict(result)
    status = int(payload.pop("code", ok_code if payload.get("ok") else err_code))
    return jsonify(payload), status


def parse_safe_int(value: Any, default: int, minimum: int = 1, maximum: int = 5) -> int:
    """Parse an integer safely and clamp within `[minimum, maximum]`."""
    try:
        parsed = int(value if value is not None else default)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def require_request_access(
    conn: sqlite3.Connection,
    request_id: int,
    user: sqlite3.Row,
    *,
    requester_only: bool = False,
    error_message: str = "Access denied",
) -> tuple[sqlite3.Row | None, tuple[Any, int] | None]:
    """Fetch request row and enforce role/ownership access control."""
    row = conn.execute(
        "SELECT requester_id, guardian_id, assigned_helper_id FROM help_requests WHERE id = ?",
        (request_id,),
    ).fetchone()
    if not row:
        return None, (jsonify({"ok": False, "error": "Request not found"}), 404)

    if user["role"] == "community_admin":
        return row, None

    allowed_ids = (row["requester_id"], row["guardian_id"]) if requester_only else (
        row["requester_id"],
        row["guardian_id"],
        row["assigned_helper_id"],
    )
    if user["id"] not in allowed_ids:
        return None, (jsonify({"ok": False, "error": error_message}), 403)
    return row, None
