"""Konfigurasi aplikasi Flask untuk Neon PostgreSQL dan Vercel."""

from __future__ import annotations

import os
from dotenv import load_dotenv
from sqlalchemy.pool import NullPool

load_dotenv()


def _normalize_database_url(raw_url: str | None) -> str:
    """Normalisasi connection string Neon PostgreSQL untuk SQLAlchemy 2 + psycopg3."""
    if not raw_url:
        return "sqlite:///koperasi_dev.db"

    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)

    return url


def _is_vercel() -> bool:
    return os.getenv("VERCEL") == "1"


class BaseConfig:
    """Konfigurasi dasar aplikasi."""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-ubah-di-production")

    # Database Neon PostgreSQL
    SQLALCHEMY_DATABASE_URI = _normalize_database_url(os.getenv("DATABASE_URL"))
    SQLALCHEMY_DIRECT_URI = _normalize_database_url(
        os.getenv("DIRECT_URL") or os.getenv("DATABASE_URL")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Optimasi koneksi serverless untuk Vercel + Neon Pooled URL
    if _is_vercel():
        SQLALCHEMY_ENGINE_OPTIONS = {
            "poolclass": NullPool,
            "pool_pre_ping": True,
        }
    else:
        SQLALCHEMY_ENGINE_OPTIONS = {
            "pool_pre_ping": True,
            "pool_recycle": 300,
        }

    # Upload file (Foto KTP & Bukti Bayar)
    STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "local")
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", "app/static/uploads")
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH_MB", "5")) * 1024 * 1024
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "pdf"}
    BLOB_READ_WRITE_TOKEN = os.getenv("BLOB_READ_WRITE_TOKEN", "")

    # Konfigurasi Email / SMTP (Modul 10)
    MAIL_SERVER = os.getenv("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USE_TLS = os.getenv("MAIL_USE_TLS", "true").lower() == "true"
    MAIL_USERNAME = os.getenv("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", "")
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER", "koperasi@example.com")

    # Secret untuk verifikasi request Vercel Cron Job
    CRON_SECRET = os.getenv("CRON_SECRET", "")


class DevelopmentConfig(BaseConfig):
    DEBUG = True


class ProductionConfig(BaseConfig):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"


class TestingConfig(BaseConfig):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}
