"""Configuration management for HumanNet.AI."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _resolve_db_path() -> str:
    """Resolve SQLite DB path relative to project root so restarts always use the same file."""
    raw = os.getenv("HUMANNET_DB_PATH", "").strip()
    if not raw:
        return str(BASE_DIR / "humannet.db")
    p = Path(raw)
    return str(p if p.is_absolute() else (BASE_DIR / p).resolve())


def _resolve_secret_key() -> str:
    """Return configured SECRET_KEY or persist one locally so sessions survive restarts."""
    env_key = os.getenv("SECRET_KEY", "").strip()
    if env_key:
        return env_key
    secret_file = BASE_DIR / ".humannet_secret"
    if secret_file.exists():
        stored = secret_file.read_text(encoding="utf-8").strip()
        if stored:
            return stored
    generated = secrets.token_hex(32)
    try:
        secret_file.write_text(generated, encoding="utf-8")
    except OSError:
        return "humannet-local-persistent-secret-key"
    return generated


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    secret_key: str = _resolve_secret_key()
    db_path: str = _resolve_db_path()
    host: str = os.getenv("HOST", "127.0.0.1")
    port: int = int(os.getenv("PORT", "5000"))
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "").strip()
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
    osrm_base_url: str = os.getenv("OSRM_BASE_URL", "https://router.project-osrm.org").strip().rstrip("/")

    # HumanNet Field Shield & Responder Security constants
    max_pin_attempts: int = 5
    pin_length: int = 4
    sos_escalation_radius_km: float = 5.0
    checkin_interval_minutes: int = 10


def get_settings() -> Settings:
    """Return active Settings instance reflecting current environment."""
    return Settings(
        secret_key=_resolve_secret_key(),
        db_path=_resolve_db_path(),
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5000")),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip(),
        osrm_base_url=os.getenv("OSRM_BASE_URL", "https://router.project-osrm.org").strip().rstrip("/"),
    )
