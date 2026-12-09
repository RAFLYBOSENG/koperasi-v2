"""Modul 5: Master & Alur Pinjaman."""

from flask import Blueprint

pinjaman_bp = Blueprint("pinjaman", __name__)

from app.modules.pinjaman import routes  # noqa: E402, F401
