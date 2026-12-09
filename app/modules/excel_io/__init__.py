"""Modul 9: Import dan Export Excel."""

from flask import Blueprint

excel_io_bp = Blueprint("excel_io", __name__)

from app.modules.excel_io import routes  # noqa: E402, F401
