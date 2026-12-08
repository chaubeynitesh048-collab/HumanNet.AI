"""Shared pytest fixtures creating an isolated SQLite database and role-authenticated clients."""

from __future__ import annotations

import pytest

from humannet import create_app


@pytest.fixture()
def app(tmp_path):
    db_file = tmp_path / "test_humannet.db"
    application = create_app(
        {
            "TESTING": True,
            "DB_PATH": str(db_file),
            "SECRET_KEY": "pytest-secret-key",
        }
    )
    return application


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def requester_client(app):
    c = app.test_client()
    res = c.post(
        "/api/auth/login",
        json={"portal": "requester", "phone": "9811004102", "password": "User@123"},
    )
    assert res.status_code == 200
    return c


@pytest.fixture()
def captain_client(app):
    c = app.test_client()
    res = c.post(
        "/api/auth/login",
        json={
            "portal": "captain",
            "humannet_code": "HN-CAP-901",
            "phone": "9811003011",
            "password": "Captain@123",
        },
    )
    assert res.status_code == 200
    return c


@pytest.fixture()
def admin_client(app):
    c = app.test_client()
    res = c.post(
        "/api/auth/login",
        json={
            "portal": "admin",
            "humannet_code": "HN-ADM-001",
            "phone": "9811000001",
            "password": "Admin@123",
        },
    )
    assert res.status_code == 200
    return c
