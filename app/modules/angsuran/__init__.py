"""Modul 6: Jadwal & Pembayaran Angsuran."""

from flask import Blueprint

angsuran_bp = Blueprint("angsuran", __name__)

from app.modules.angsuran import routes  # noqa: E402, F401
