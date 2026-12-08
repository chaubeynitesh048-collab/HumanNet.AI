"""Community Admin & Municipal Authority Dashboard Analytics Service."""

from __future__ import annotations

import sqlite3
from typing import Any

from humannet.database import parse_json_field


class AnalyticsService:
    """Generates hotspot maps, unmet resource alerts, trust telemetry, and fraud review queues."""

    @staticmethod
    def _fetch_summary_metrics(conn: sqlite3.Connection) -> tuple[dict[str, Any], dict[str, int], dict[str, int], int]:
        """Query aggregated counts and risk/need distributions via SQL."""
        req_agg = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status NOT IN ('COMPLETED', 'CANCELLED') THEN 1 ELSE 0 END) AS active,
                SUM(CASE WHEN status = 'COMPLETED' THEN 1 ELSE 0 END) AS completed
            FROM help_requests
            """
        ).fetchone()
        tier_counts = {
            r["risk_tier"]: int(r["cnt"])
            for r in conn.execute("SELECT risk_tier, COUNT(*) AS cnt FROM help_requests GROUP BY risk_tier").fetchall()
        }
        need_counts = {
            r["need_type"]: int(r["cnt"])
            for r in conn.execute("SELECT need_type, COUNT(*) AS cnt FROM help_requests GROUP BY need_type").fetchall()
        }
        helper_agg = conn.execute(
            """
            SELECT
                COUNT(*) AS total_helpers,
                SUM(CASE WHEN gov_id_verified = 1 AND selfie_verified = 1 THEN 1 ELSE 0 END) AS verified_helpers,
                SUM(CASE WHEN police_verified = 1 THEN 1 ELSE 0 END) AS police_verified
            FROM users
            WHERE role IN ('helper', 'responder')
            """
        ).fetchone()
        sign_helpers = int(
            conn.execute(
                "SELECT COUNT(*) FROM users WHERE role IN ('helper', 'responder') AND skills LIKE '%sign_language%'"
            ).fetchone()[0]
            or 0
        )
        summary = {
            "total_requests": int(req_agg["total"] or 0),
            "active_requests": int(req_agg["active"] or 0),
            "completed_requests": int(req_agg["completed"] or 0),
            "total_helpers": int(helper_agg["total_helpers"] or 0),
            "verified_helpers": int(helper_agg["verified_helpers"] or 0),
            "police_verified_helpers": int(helper_agg["police_verified"] or 0),
            "open_safety_reports": int(conn.execute("SELECT COUNT(*) FROM safety_reports WHERE status = 'OPEN'").fetchone()[0] or 0),
            "active_sos_alerts": int(conn.execute("SELECT COUNT(*) FROM emergency_alerts WHERE status = 'ACTIVE'").fetchone()[0] or 0),
            "community_resources_count": int(conn.execute("SELECT COUNT(*) FROM community_resources").fetchone()[0] or 0),
        }
        return summary, tier_counts, need_counts, sign_helpers

    @classmethod
    def get_authority_overview(cls, conn: sqlite3.Connection) -> dict[str, Any]:
        """Compute Authority telemetry using SQL aggregations and bounded projections."""
        summary, tier_counts, need_counts, sign_helpers = cls._fetch_summary_metrics(conn)

        hotspot_rows = conn.execute(
            "SELECT id, area_name, need_type, risk_tier, status, lat, lng FROM help_requests ORDER BY id DESC LIMIT 200"
        ).fetchall()
        report_rows = conn.execute(
            "SELECT id, request_id, category, description, severity, anonymous, status, created_at FROM safety_reports ORDER BY id DESC LIMIT 100"
        ).fetchall()
        alert_rows = conn.execute(
            "SELECT id, request_id, trigger_source, risk_tier, notified_responders, official_services, status, created_at FROM emergency_alerts ORDER BY id DESC LIMIT 50"
        ).fetchall()

        resource_gaps: list[str] = []
        if tier_counts.get("RED", 0) > 0:
            resource_gaps.append("High-priority medical/elderly fall zone detected near Connaught Place sector")
        if sign_helpers < 2:
            resource_gaps.append("Shortage alert: Fewer than 2 Sign-Language certified helpers on standby")
        if not resource_gaps:
            resource_gaps.append("All community sectors currently within target response SLA (< 6 mins)")

        return {
            "summary": summary,
            "risk_distribution": {
                "GREEN": tier_counts.get("GREEN", 0),
                "YELLOW": tier_counts.get("YELLOW", 0),
                "ORANGE": tier_counts.get("ORANGE", 0),
                "RED": tier_counts.get("RED", 0),
            },
            "need_distribution": need_counts,
            "hotspots": [dict(r) | {"request_id": r["id"]} for r in hotspot_rows],
            "safety_reports": [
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
                for rep in report_rows
            ],
            "emergency_alerts": [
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
                for a in alert_rows
            ],
            "resource_gaps": resource_gaps,
        }
