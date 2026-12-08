"""SQLite database management and schema initialization for HumanNet.AI."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from flask import current_app, g

_ALLOWED_MIGRATION_TABLES = frozenset({"users", "help_requests", "community_resources"})
_SAFE_SQL_IDENT = frozenset({
    "country", "state", "district", "pincode",
    "TEXT NOT NULL DEFAULT 'India'",
    "TEXT NOT NULL DEFAULT 'Delhi'",
    "TEXT NOT NULL DEFAULT 'New Delhi'",
    "TEXT NOT NULL DEFAULT '110001'",
})


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'requester',
    humannet_code TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    otp_reset_code TEXT DEFAULT '',
    gender TEXT NOT NULL DEFAULT 'any',
    phone_raw TEXT UNIQUE NOT NULL,
    phone_masked TEXT NOT NULL,
    phone_hash TEXT NOT NULL,
    email TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT 'India',
    state TEXT NOT NULL DEFAULT 'Delhi',
    district TEXT NOT NULL DEFAULT 'New Delhi',
    city TEXT NOT NULL DEFAULT 'Delhi',
    pincode TEXT NOT NULL DEFAULT '110001',
    lat REAL NOT NULL DEFAULT 28.6139,
    lng REAL NOT NULL DEFAULT 77.2090,
    area_name TEXT NOT NULL DEFAULT 'Central Delhi',
    gps_enabled INTEGER NOT NULL DEFAULT 1,
    languages TEXT NOT NULL DEFAULT '["Hindi", "English"]',
    skills TEXT NOT NULL DEFAULT '[]',
    certifications TEXT NOT NULL DEFAULT '[]',
    availability_window TEXT NOT NULL DEFAULT '9:00 AM - 9:00 PM',
    is_available INTEGER NOT NULL DEFAULT 1,
    trust_score REAL NOT NULL DEFAULT 4.5,
    completed_requests INTEGER NOT NULL DEFAULT 0,
    response_time_min REAL NOT NULL DEFAULT 5.0,
    reliability_pct REAL NOT NULL DEFAULT 95.0,
    phone_verified INTEGER NOT NULL DEFAULT 1,
    email_verified INTEGER NOT NULL DEFAULT 1,
    gov_id_verified INTEGER NOT NULL DEFAULT 0,
    gov_id_type TEXT DEFAULT '',
    gov_id_number_masked TEXT DEFAULT '',
    gov_id_hash TEXT DEFAULT '',
    gov_id_doc_name TEXT DEFAULT '',
    selfie_verified INTEGER NOT NULL DEFAULT 0,
    police_verified INTEGER NOT NULL DEFAULT 0,
    safety_tag_id TEXT DEFAULT '',
    karma_points INTEGER NOT NULL DEFAULT 0,
    safety_gear_checked INTEGER NOT NULL DEFAULT 1,
    emergency_contact_name TEXT DEFAULT '',
    emergency_contact_phone TEXT DEFAULT '',
    bio TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mobile_otps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    phone_raw TEXT NOT NULL,
    otp_code TEXT NOT NULL,
    verified INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS help_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    requester_id INTEGER NOT NULL,
    guardian_id INTEGER,
    beneficiary_name TEXT NOT NULL DEFAULT '',
    raw_text TEXT NOT NULL,
    channel TEXT NOT NULL DEFAULT 'web',
    need_type TEXT NOT NULL,
    tasks TEXT NOT NULL DEFAULT '[]',
    urgency_level TEXT NOT NULL DEFAULT 'normal',
    risk_tier TEXT NOT NULL DEFAULT 'GREEN',
    risk_score REAL NOT NULL DEFAULT 15.0,
    risk_reasons TEXT NOT NULL DEFAULT '[]',
    skills_required TEXT NOT NULL DEFAULT '[]',
    language_preference TEXT NOT NULL DEFAULT 'Hindi/English',
    accessibility_needs TEXT NOT NULL DEFAULT '[]',
    female_helper_preferred INTEGER NOT NULL DEFAULT 0,
    radius_km REAL NOT NULL DEFAULT 5.0,
    country TEXT NOT NULL DEFAULT 'India',
    state TEXT NOT NULL DEFAULT 'Delhi',
    district TEXT NOT NULL DEFAULT 'New Delhi',
    city TEXT NOT NULL DEFAULT 'Delhi',
    pincode TEXT NOT NULL DEFAULT '110001',
    gps_enabled INTEGER NOT NULL DEFAULT 1,
    lat REAL NOT NULL DEFAULT 28.6139,
    lng REAL NOT NULL DEFAULT 77.2090,
    area_name TEXT NOT NULL DEFAULT 'Central Delhi',
    duration_minutes INTEGER NOT NULL DEFAULT 60,
    status TEXT NOT NULL DEFAULT 'OPEN',
    assigned_helper_id INTEGER,
    start_pin_hash TEXT DEFAULT '',
    start_pin_plain TEXT DEFAULT '',
    pin_attempts INTEGER NOT NULL DEFAULT 0,
    pin_verified INTEGER NOT NULL DEFAULT 0,
    live_share_token TEXT DEFAULT '',
    helper_lat REAL,
    helper_lng REAL,
    captain_gps_history TEXT NOT NULL DEFAULT '[]',
    last_checkin_at TEXT DEFAULT '',
    checkin_status TEXT NOT NULL DEFAULT 'OK',
    ai_confidence REAL NOT NULL DEFAULT 0.85,
    ai_provider TEXT NOT NULL DEFAULT 'HumanNet-Hybrid-AI',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (requester_id) REFERENCES users(id),
    FOREIGN KEY (assigned_helper_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER NOT NULL,
    sender_id INTEGER NOT NULL,
    sender_role TEXT NOT NULL,
    content TEXT NOT NULL,
    redacted_content TEXT NOT NULL,
    safety_verdict TEXT NOT NULL DEFAULT 'SAFE',
    safety_flags TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    FOREIGN KEY (request_id) REFERENCES help_requests(id)
);

CREATE TABLE IF NOT EXISTS safety_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER,
    reporter_id INTEGER,
    reported_user_id INTEGER,
    category TEXT NOT NULL,
    description TEXT NOT NULL,
    anonymous INTEGER NOT NULL DEFAULT 1,
    severity TEXT NOT NULL DEFAULT 'MEDIUM',
    status TEXT NOT NULL DEFAULT 'OPEN',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS emergency_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER NOT NULL,
    trigger_source TEXT NOT NULL,
    risk_tier TEXT NOT NULL,
    notified_responders TEXT NOT NULL DEFAULT '[]',
    notified_contacts TEXT NOT NULL DEFAULT '[]',
    official_services TEXT NOT NULL DEFAULT '[]',
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at TEXT NOT NULL,
    FOREIGN KEY (request_id) REFERENCES help_requests(id)
);

CREATE TABLE IF NOT EXISTS ratings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER NOT NULL,
    rater_id INTEGER NOT NULL,
    ratee_id INTEGER NOT NULL,
    stars INTEGER NOT NULL,
    safety_rating INTEGER NOT NULL DEFAULT 5,
    thank_you_note TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS community_resources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT 'India',
    state TEXT NOT NULL DEFAULT 'Delhi',
    district TEXT NOT NULL DEFAULT 'New Delhi',
    city TEXT NOT NULL DEFAULT 'Delhi',
    pincode TEXT NOT NULL DEFAULT '110001',
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    address TEXT NOT NULL,
    phone TEXT NOT NULL,
    open_24x7 INTEGER NOT NULL DEFAULT 0,
    capacity_status TEXT NOT NULL DEFAULT 'Available'
);

CREATE TABLE IF NOT EXISTS sms_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    direction TEXT NOT NULL DEFAULT 'OUTBOUND',
    recipient_user_id INTEGER,
    recipient_role TEXT NOT NULL DEFAULT 'requester',
    recipient_name TEXT NOT NULL DEFAULT '',
    sender_phone_masked TEXT NOT NULL,
    raw_sms TEXT NOT NULL,
    reply_sms TEXT NOT NULL,
    request_id INTEGER,
    created_at TEXT NOT NULL
);
"""


def utc_now() -> str:
    """Return ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()


def hash_identifier(value: str) -> str:
    """Return a truncated SHA-256 hex digest for privacy-preserving identifier indexing."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def log_sms(
    conn: sqlite3.Connection,
    *,
    direction: str = "OUTBOUND",
    recipient_user_id: int | None,
    recipient_role: str,
    recipient_name: str,
    sender_phone_masked: str,
    raw_sms: str,
    reply_sms: str,
    request_id: int | None = None,
    created_at: str | None = None,
) -> None:
    """Insert an SMS dispatch or inbound log entry into `sms_logs`."""
    conn.execute(
        """
        INSERT INTO sms_logs (
            direction, recipient_user_id, recipient_role, recipient_name,
            sender_phone_masked, raw_sms, reply_sms, request_id, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            direction,
            recipient_user_id,
            recipient_role,
            recipient_name,
            sender_phone_masked,
            raw_sms,
            reply_sms,
            request_id,
            created_at or utc_now(),
        ),
    )


def get_connection(db_path: str) -> sqlite3.Connection:
    """Create a configured SQLite connection with row dictionary access and tuned PRAGMAs."""
    conn = sqlite3.connect(db_path, check_same_thread=False, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA temp_store = MEMORY;")
    conn.execute("PRAGMA cache_size = -16000;")
    conn.execute("PRAGMA mmap_size = 67108864;")
    conn.execute("PRAGMA busy_timeout = 10000;")
    return conn


def get_db() -> sqlite3.Connection:
    """Get or create per-request SQLite connection bound to Flask app context."""
    if "db" not in g:
        db_path = current_app.config["DB_PATH"]
        g.db = get_connection(db_path)
    return g.db


def close_db(_error: BaseException | None = None) -> None:
    """Close per-request database connection on teardown."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def db_session(db_path: str) -> Iterator[sqlite3.Connection]:
    """Context manager for standalone scripts and tests."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    """Add a missing column safely for seamless schema upgrades on existing DB files."""
    if table not in _ALLOWED_MIGRATION_TABLES:
        raise ValueError(f"Unsupported migration table: {table}")
    if column not in _SAFE_SQL_IDENT or definition not in _SAFE_SQL_IDENT:
        raise ValueError(f"Unsupported column migration: {column}")
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


INDEX_STATEMENTS = (
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_phone_raw ON users(phone_raw)",
    "CREATE INDEX IF NOT EXISTS idx_users_humannet_code ON users(humannet_code)",
    "CREATE INDEX IF NOT EXISTS idx_users_role_avail_loc ON users(role, is_available, gps_enabled, lat, lng)",
    "CREATE INDEX IF NOT EXISTS idx_mobile_otps_phone_id ON mobile_otps(phone_raw, id DESC)",
    "CREATE INDEX IF NOT EXISTS idx_requests_status_loc ON help_requests(status, lat, lng)",
    "CREATE INDEX IF NOT EXISTS idx_requests_requester ON help_requests(requester_id, guardian_id, id DESC)",
    "CREATE INDEX IF NOT EXISTS idx_requests_helper ON help_requests(assigned_helper_id, id DESC)",
    "CREATE INDEX IF NOT EXISTS idx_messages_request_id ON messages(request_id, id ASC)",
    "CREATE INDEX IF NOT EXISTS idx_alerts_request_status ON emergency_alerts(request_id, status, id DESC)",
    "CREATE INDEX IF NOT EXISTS idx_sms_recipient ON sms_logs(recipient_user_id, id DESC)",
    "CREATE INDEX IF NOT EXISTS idx_resources_cat_city ON community_resources(category, city)",
    "CREATE INDEX IF NOT EXISTS idx_reports_status ON safety_reports(status, id DESC)",
)


def init_db(db_path: str) -> None:
    """Initialize all database tables, indexes, and non-destructive migrations."""
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        for table in ("users", "help_requests", "community_resources"):
            _ensure_column(conn, table, "country", "TEXT NOT NULL DEFAULT 'India'")
            _ensure_column(conn, table, "state", "TEXT NOT NULL DEFAULT 'Delhi'")
            _ensure_column(conn, table, "district", "TEXT NOT NULL DEFAULT 'New Delhi'")
            _ensure_column(conn, table, "pincode", "TEXT NOT NULL DEFAULT '110001'")
        for stmt in INDEX_STATEMENTS:
            conn.execute(stmt)


def parse_json_field(raw: Any, default: Any = None) -> Any:
    """Safely parse a JSON text field from SQLite."""
    if raw is None:
        return [] if default is None else default
    if isinstance(raw, (list, dict)):
        return raw
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return [] if default is None else default
