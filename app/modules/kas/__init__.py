"""Modul 7: Kas Koperasi."""

from flask import Blueprint

kas_bp = Blueprint("kas", __name__)

from app.modules.kas import routes  # noqa: E402, F401
