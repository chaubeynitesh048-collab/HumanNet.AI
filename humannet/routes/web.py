"""Web UI routes serving the HumanNet.AI application."""

from __future__ import annotations

from flask import Blueprint, render_template

web_bp = Blueprint("web", __name__)


@web_bp.get("/")
def index():
    """Render the main HumanNet.AI interactive web application."""
    return render_template("index.html")
