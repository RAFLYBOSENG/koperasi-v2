"""Modul 2: Dashboard Ringkasan Koperasi."""

from flask import Blueprint

dashboard_bp = Blueprint("dashboard", __name__)

from app.modules.dashboard import routes  # noqa: E402, F401
