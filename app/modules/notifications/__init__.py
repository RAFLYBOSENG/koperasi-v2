"""Modul 10: Notifikasi Email Pengingat Jatuh Tempo."""

from flask import Blueprint

notifications_bp = Blueprint("notifications", __name__)

from app.modules.notifications import routes  # noqa: E402, F401
