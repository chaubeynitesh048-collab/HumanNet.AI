"""Authenticated & role-locked REST API blueprint aggregating modular route submodules."""

from __future__ import annotations

from humannet.routes import auth_routes, community_routes, helper_routes, request_routes  # noqa: F401
from humannet.routes.shared import api_bp, login_required, roles_required

__all__ = ["api_bp", "login_required", "roles_required"]
