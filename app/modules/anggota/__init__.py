"""Modul 3: Data Anggota."""

from flask import Blueprint

anggota_bp = Blueprint("anggota", __name__)

from app.modules.anggota import routes  # noqa: E402, F401
