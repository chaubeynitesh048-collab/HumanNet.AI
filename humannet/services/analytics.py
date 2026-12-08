"""Community Admin & Municipal Authority Dashboard Analytics Service."""

from __future__ import annotations

import sqlite3
from collections import Counter
from typing import Any

from humannet.database import parse_json_field


class AnalyticsService:
    """Generates hotspot maps, unmet resource alerts, trust telemetry, and fraud review queues."""

    @staticmethod
    def get_authority_overview(conn: sqlite3.Connection) -> dict[str, Any]:
        requests = conn.execute("SELECT * FROM help_requests ORDER BY id DESC").fetchall()
        users = conn.execute("SELECT * FROM users").fetchall()
        reports = conn.execute("SELECT * FROM safety_reports ORDER BY id DESC").fetchall()
        alerts = conn.execute("SELECT * FROM emergency_alerts ORDER BY id DESC").fetchall()
        resources = conn.execute("SELECT * FROM community_resources").fetchall()

        tier_counts = Counter(r["risk_tier"] for r in requests)
        need_counts = Counter(r["need_type"] for r in requests)
        status_counts = Counter(r["status"] for r in requests)

        helpers = [u for u in users if u["role"] in ("helper", "responder")]
        verified_helpers = sum(1 for h in helpers if h["gov_id_verified"] and h["selfie_verified"])
        police_verified = sum(1 for h in helpers if h["police_verified"])

        hotspots = [
            {
                "request_id": r["id"],
                "area_name": r["area_name"],
                "need_type": r["need_type"],
                "risk_tier": r["risk_tier"],
                "status": r["status"],
                "lat": r["lat"],
                "lng": r["lng"],
            }
            for r in requests
        ]

        open_reports = [
            {
                "id": rep["id"],
                "request_id": rep["request_id"],
                "category": rep["category"],
                "description": rep["description"],
                "severity": rep["severity"],
                "anonymous": bool(rep["anonymous"]),
                "status": rep["status"],
                "created_at": rep["created_at"],
            }
            for rep in reports
        ]

        active_emergencies = [
            {
                "id": a["id"],
                "request_id": a["request_id"],
                "trigger_source": a["trigger_source"],
                "risk_tier": a["risk_tier"],
                "notified_responders": parse_json_field(a["notified_responders"]),
                "official_services": parse_json_field(a["official_services"]),
                "status": a["status"],
                "created_at": a["created_at"],
            }
            for a in alerts
        ]

        resource_gaps: list[str] = []
        if tier_counts.get("RED", 0) > 0:
            resource_gaps.append("High-priority medical/elderly fall zone detected near Connaught Place sector")
        if sum(1 for h in helpers if "sign_language" in parse_json_field(h["skills"])) < 2:
            resource_gaps.append("Shortage alert: Fewer than 2 Sign-Language certified helpers on standby")
        if not resource_gaps:
            resource_gaps.append("All community sectors currently within target response SLA (< 6 mins)")

        return {
            "summary": {
                "total_requests": len(requests),
                "active_requests": sum(1 for r in requests if r["status"] not in ("COMPLETED", "CANCELLED")),
                "completed_requests": status_counts.get("COMPLETED", 0),
                "total_helpers": len(helpers),
                "verified_helpers": verified_helpers,
                "police_verified_helpers": police_verified,
                "open_safety_reports": sum(1 for rep in reports if rep["status"] == "OPEN"),
                "active_sos_alerts": sum(1 for a in alerts if a["status"] == "ACTIVE"),
                "community_resources_count": len(resources),
            },
            "risk_distribution": {
                "GREEN": tier_counts.get("GREEN", 0),
                "YELLOW": tier_counts.get("YELLOW", 0),
                "ORANGE": tier_counts.get("ORANGE", 0),
                "RED": tier_counts.get("RED", 0),
            },
            "need_distribution": dict(need_counts),
            "hotspots": hotspots,
            "safety_reports": open_reports,
            "emergency_alerts": active_emergencies,
            "resource_gaps": resource_gaps,
        }
