"""Flask application factory for HumanNet.AI."""

from __future__ import annotations

from datetime import timedelta
from flask import Flask, jsonify, request

from humannet.config import get_settings
from humannet.database import close_db, db_session, init_db
from humannet.routes.api import api_bp
from humannet.routes.web import web_bp
from humannet.seed import seed_database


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

    if test_config:
        app.config.update(test_config)

    init_db(app.config["DB_PATH"])
    with db_session(app.config["DB_PATH"]) as conn:
        seed_database(conn)

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "geolocation=(self), microphone=(self)")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' https://unpkg.com; "
            "style-src 'self' 'unsafe-inline' https://unpkg.com https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com data:; "
            "img-src 'self' data: blob: https://*.tile.openstreetmap.org https://*.basemaps.cartocdn.com https://unpkg.com; "
            "connect-src 'self' https://nominatim.openstreetmap.org https://router.project-osrm.org https://*.tile.openstreetmap.org;",
        )
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store, max-age=0"
        return response

    @app.errorhandler(404)
    def handle_404(err):
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": "API endpoint not found"}), 404
        return err

    @app.errorhandler(405)
    def handle_405(err):
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": "Method not allowed"}), 405
        return err

    @app.errorhandler(500)
    def handle_500(err):
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "error": "Internal server error"}), 500
        return err

    app.teardown_appcontext(close_db)
    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp)
    return app
