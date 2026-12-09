"""Modul 8: Laporan Dasar & SHU Koperasi."""

from flask import Blueprint

laporan_bp = Blueprint("laporan", __name__)

from app.modules.laporan import routes  # noqa: E402, F401
