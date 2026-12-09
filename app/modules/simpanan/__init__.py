"""Modul 4: Master & Transaksi Simpanan."""

from flask import Blueprint

simpanan_bp = Blueprint("simpanan", __name__)

from app.modules.simpanan import routes  # noqa: E402, F401
