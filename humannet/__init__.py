"""Flask application factory for HumanNet.AI."""

from __future__ import annotations

import gzip
from datetime import timedelta
from flask import Flask, jsonify, request

from humannet.config import get_settings
from humannet.database import close_db, db_session, init_db
from humannet.routes.api import api_bp
from humannet.routes.web import web_bp
from humannet.seed import seed_database

_COMPRESSIBLE_PREFIXES = ("text/", "application/json", "application/javascript", "image/svg+xml")


def create_app(test_config: dict | None = None) -> Flask:
    """Create and configure the HumanNet.AI Flask application."""
    settings = get_settings()
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )
    app.config["SECRET_KEY"] = settings.secret_key
    app.config["DB_PATH"] = settings.db_path
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 86400
    app.config["MAX_CONTENT_LENGTH"] = 256 * 1024

    if test_config:
        app.config.update(test_config)

    init_db(app.config["DB_PATH"])
    with db_session(app.config["DB_PATH"]) as conn:
        seed_database(conn)

    @app.after_request
    def apply_security_headers(response):
        """Attach strict CSP, anti-clickjacking, cache, and optional gzip compression headers."""
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "geolocation=(self), microphone=(self)")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self' https://unpkg.com; "
            "style-src 'self' 'unsafe-inline' https://unpkg.com https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com data:; "
            "img-src 'self' data: blob: https://*.tile.openstreetmap.org https://*.basemaps.cartocdn.com https://unpkg.com; "
            "connect-src 'self' https://nominatim.openstreetmap.org https://router.project-osrm.org https://*.tile.openstreetmap.org;",
        )
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store, max-age=0"
        elif request.path.startswith("/static/"):
            response.headers.setdefault("Cache-Control", "public, max-age=3600")

        # Gzip-compress large text/JSON/JS/CSS payloads when client accepts gzip
        accept_enc = request.headers.get("Accept-Encoding", "")
        if (
            "gzip" in accept_enc
            and not response.direct_passthrough
            and "Content-Encoding" not in response.headers
            and response.status_code in (200, 201)
            and any(response.mimetype.startswith(p) for p in _COMPRESSIBLE_PREFIXES)
        ):
            raw_data = response.get_data()
            if len(raw_data) > 512:
                compressed = gzip.compress(raw_data, compresslevel=5)
                if len(compressed) < len(raw_data):
                    response.set_data(compressed)
                    response.headers["Content-Encoding"] = "gzip"
                    response.headers["Content-Length"] = str(len(compressed))
                    response.headers.add("Vary", "Accept-Encoding")
        return response

    @app.errorhandler(404)
    def handle_404(err):
        """Return structured JSON 404 for API endpoints."""
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": "API endpoint not found"}), 404
        return err

    @app.errorhandler(405)
    def handle_405(err):
        """Return structured JSON 405 for unsupported API HTTP methods."""
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": "Method not allowed"}), 405
        return err

    @app.errorhandler(413)
    def handle_413(err):
        """Return structured JSON 413 when request body exceeds MAX_CONTENT_LENGTH."""
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": "Request payload too large (max 256 KB)."}), 413
        return err

    @app.errorhandler(500)
    def handle_500(err):
        """Return structured JSON 500 without leaking tracebacks on API errors."""
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": "Internal server error"}), 500
        return err

    app.teardown_appcontext(close_db)
    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp)
    return app
