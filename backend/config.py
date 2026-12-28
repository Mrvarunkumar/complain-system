"""
Application configuration.

Every setting is read from the environment so the same code runs in
development and production. In production, DATABASE_URL MUST point at
your Neon PostgreSQL connection string, e.g.

    postgresql://USER:PASSWORD@ep-xxxx.neon.tech/dbname?sslmode=require

For local development without a Neon database yet, DATABASE_URL may be
left unset and the app falls back to a local SQLite file so you can run
and test the API immediately -- this fallback is for development only
and must never be used in production.
"""

import os
from datetime import timedelta

from dotenv import load_dotenv

basedir = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))

# Load environment variables from backend/.env (preferred) or project-root .env.
# This keeps local setup aligned with README while not overriding real env vars.
_backend_env = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
_root_env = os.path.join(basedir, ".env")
load_dotenv(_backend_env)
load_dotenv(_root_env)


def _bool(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _database_url():
    default_sqlite = "sqlite:///" + os.path.join(basedir, "dev.db")
    url = (os.environ.get("DATABASE_URL") or "").strip()
    if not url:
        return default_sqlite

    # Ignore the shipped .env.example placeholder so local dev works out of the box.
    # (Users should replace this with their real Neon connection string.)
    placeholder_markers = (
        "USER:PASSWORD@",
        "ep-xxxx-xxxx",
        "ep-xxxx.us-east-2.aws.neon.tech",
    )
    if any(marker in url for marker in placeholder_markers):
        return default_sqlite

    # Neon sometimes hands out "postgres://" URLs; SQLAlchemy 1.4+/2.x needs "postgresql://".
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)

    # SQLAlchemy 2.1+ defaults "postgresql://" to the psycopg (v3) driver, but this
    # project depends on psycopg2-binary. Force the psycopg2 driver when no explicit
    # driver is specified so the URL works with the installed dependency.
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg2://", 1)

    return url


class Config:
    # --- Core ---
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")
    ENV = os.environ.get("FLASK_ENV", "development")
    DEBUG = ENV == "development"

    # --- Database ---
    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # --- Auth / JWT ---
    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "dev-jwt-secret-change-me")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=8)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=14)
    JWT_TOKEN_LOCATION = ["headers", "cookies"]
    JWT_COOKIE_SECURE = ENV == "production"
    JWT_COOKIE_CSRF_PROTECT = True
    JWT_COOKIE_SAMESITE = "Lax"
    JWT_ACCESS_COOKIE_PATH = "/"
    JWT_COOKIE_HTTPONLY = True

    # --- CORS ---
    CORS_ORIGINS = [
        o.strip()
        for o in os.environ.get(
            "CORS_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500,http://localhost:5000"
        ).split(",")
        if o.strip()
    ]

    # --- File uploads ---
    _backend_dir = os.path.dirname(os.path.abspath(__file__))
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", os.path.join(_backend_dir, "uploads"))
    MAX_CONTENT_LENGTH = 6 * 1024 * 1024  # 6 MB hard cap per request
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
    # If set, images are uploaded to Cloudinary instead of local disk.
    CLOUDINARY_URL = os.environ.get("CLOUDINARY_URL")

    # --- AI classification ---
    AI_CONFIDENCE_THRESHOLD = float(os.environ.get("AI_CONFIDENCE_THRESHOLD", 0.55))
    AI_MODEL_PATH = os.environ.get(
        "AI_MODEL_PATH", os.path.join(basedir, "ml", "complaint_model.pkl")
    )

    # --- Email (SMTP) ---
    MAIL_SERVER = os.environ.get("MAIL_SERVER")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 587))
    MAIL_USE_TLS = _bool(os.environ.get("MAIL_USE_TLS"), True)
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER = os.environ.get(
        "MAIL_DEFAULT_SENDER", "no-reply@smartcomplaint.gov"
    )
    MAIL_SUPPRESS_SEND = not _bool(os.environ.get("MAIL_ENABLED"), False)

    # --- Rate limiting ---
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")

    # --- SLA defaults (hours), used only to seed sla_configurations ---
    DEFAULT_SLA_HOURS = {
        "Critical": 24,
        "High": 48,
        "Medium": 120,
        "Low": 168,
    }

    # --- Admin bootstrap (used only by `flask create-admin`, never hardcoded) ---
    ADMIN_SETUP_TOKEN = os.environ.get("ADMIN_SETUP_TOKEN")


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    JWT_COOKIE_CSRF_PROTECT = False
    MAIL_SUPPRESS_SEND = True
