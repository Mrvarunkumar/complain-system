import os
import sys

import pytest
from sqlalchemy.pool import StaticPool

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app import create_app  # noqa: E402
from config import TestingConfig  # noqa: E402
from extensions import db as _db  # noqa: E402
from models import (  # noqa: E402
    User,
    Department,
    ROLE_CITIZEN,
    ROLE_ADMIN,
    ROLE_STAFF,
    DEFAULT_DEPARTMENTS,
)


class _TestConfig(TestingConfig):
    # A shared in-memory SQLite database that survives across the many
    # separate connections Flask-SQLAlchemy opens during a test (plain
    # ":memory:" would give each connection its own empty database).
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_ENGINE_OPTIONS = {
        "poolclass": StaticPool,
        "connect_args": {"check_same_thread": False},
    }


@pytest.fixture()
def app():
    application = create_app(_TestConfig)
    with application.app_context():
        _db.create_all()
        for name, description in DEFAULT_DEPARTMENTS:
            _db.session.add(Department(department_name=name, description=description))
        _db.session.commit()
        yield application
        _db.session.remove()
        _db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def db(app):
    return _db


def _register_and_login(client, email, password="Passw0rd!", full_name="Test User", phone=None):
    client.post(
        "/api/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "confirm_password": password,
            "phone": phone,
        },
    )
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    token = resp.get_json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def citizen_headers(client):
    return _register_and_login(client, "citizen@example.com")


@pytest.fixture()
def other_citizen_headers(client):
    return _register_and_login(client, "other_citizen@example.com")


@pytest.fixture()
def admin_headers(app, client):
    with app.app_context():
        admin = User(full_name="City Admin", email="admin@example.com", role=ROLE_ADMIN)
        admin.set_password("AdminPass1")
        _db.session.add(admin)
        _db.session.commit()
    resp = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "AdminPass1"})
    token = resp.get_json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def roads_department(app):
    with app.app_context():
        return Department.query.filter_by(department_name="Roads Department").first().id


@pytest.fixture()
def sanitation_department(app):
    with app.app_context():
        return Department.query.filter_by(department_name="Sanitation Department").first().id


@pytest.fixture()
def staff_headers_factory(app, client):
    """Returns a function that creates + logs in a staff user for a given department id."""

    def _make(department_id, email="staff@example.com", password="StaffPass1"):
        with app.app_context():
            staff = User(
                full_name="Dept Staff",
                email=email,
                role=ROLE_STAFF,
                department_id=department_id,
            )
            staff.set_password(password)
            _db.session.add(staff)
            _db.session.commit()
        resp = client.post("/api/auth/login", json={"email": email, "password": password})
        token = resp.get_json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _make
