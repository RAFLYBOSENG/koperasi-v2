"""Application Factory untuk Koperasi Simpan Pinjam."""

from __future__ import annotations

import os
from pathlib import Path
from flask import Flask, current_app, redirect, render_template, send_from_directory, url_for

from app.config import CONFIG_MAP
from app.core.utils import format_angka_id, format_date, format_rupiah
from app.extensions import csrf, db, login_manager, mail, migrate


def create_app(config_name: str | None = None) -> Flask:
    """Membuat dan mengonfigurasi instance aplikasi Flask."""
    app = Flask(__name__, template_folder="templates", static_folder=None)

    env = config_name or os.getenv("FLASK_ENV", "development")
    config_cls = CONFIG_MAP.get(env, CONFIG_MAP["development"])
    app.config.from_object(config_cls)

    _init_extensions(app)
    _register_models()
    _register_template_helpers(app)
    _register_blueprints(app)
    _register_error_handlers(app)
    _register_root_routes(app)

    return app


def _init_extensions(app: Flask) -> None:
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    mail.init_app(app)
    csrf.init_app(app)


def _register_models() -> None:
    # Impor semua model agar terdeteksi oleh Flask-Migrate / Alembic
    import app.models  # noqa: F401


def _register_template_helpers(app: Flask) -> None:
    """Registrasi filter Jinja2 dan context processor lintas template."""
    from datetime import date
    from app.models.pinjaman import LoanStatus
    from app.models.user import UserRole

    app.jinja_env.filters["rupiah"] = format_rupiah
    app.jinja_env.filters["angka_id"] = format_angka_id
    app.jinja_env.filters["tanggal"] = format_date

    status_labels = {
        "submitted": "Diajukan",
        "verified": "Diperiksa",
        "analyzed": "Dianalisis",
        "approved": "Disetujui",
        "disbursed": "Dicairkan / Aktif",
        "paid_off": "Lunas",
        "rejected": "Ditolak",
        "pending": "Menunggu Validasi",
        "unpaid": "Belum Bayar",
        "partial": "Sebagian",
        "paid": "Lunas",
        "overdue": "Menunggak",
        "deposit": "Setoran",
        "withdrawal": "Penarikan",
        "income": "Pemasukan",
        "expense": "Pengeluaran",
    }

    metode_labels = {
        "cash": "Tunai",
        "transfer": "Transfer Bank",
        "autodebit": "Autodebit",
        "manual": "Kas Operasional",
        "savings": "Simpanan",
        "loan": "Pinjaman",
        "installment": "Angsuran",
    }

    role_labels = {
        "superadmin": "Superadmin",
        "admin": "Superadmin",
        "ketua": "Ketua",
        "anggota": "Anggota",
    }

    app.jinja_env.filters["status_label"] = lambda val: status_labels.get(str(val or ""), str(val or "-"))
    app.jinja_env.filters["metode_label"] = lambda val: metode_labels.get(
        str(val or "").lower(), str(val or "-")
    )
    app.jinja_env.filters["role_label"] = lambda val: role_labels.get(
        str(val or "").lower(), str(val or "-").title()
    )

    @app.context_processor
    def inject_globals():
        return {
            "UserRole": UserRole,
            "LoanStatus": LoanStatus,
            "today_iso": date.today().isoformat(),
        }


def _register_blueprints(app: Flask) -> None:
    """Mendaftarkan seluruh modul Blueprint Koperasi Simpan Pinjam."""
    from app.modules.auth import auth_bp
    from app.modules.dashboard import dashboard_bp
    from app.modules.anggota import anggota_bp
    from app.modules.simpanan import simpanan_bp
    from app.modules.pinjaman import pinjaman_bp
    from app.modules.angsuran import angsuran_bp
    from app.modules.kas import kas_bp
    from app.modules.laporan import laporan_bp
    from app.modules.excel_io import excel_io_bp
    from app.modules.notifications import notifications_bp

    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(dashboard_bp, url_prefix="/dashboard")
    app.register_blueprint(anggota_bp, url_prefix="/anggota")
    app.register_blueprint(simpanan_bp, url_prefix="/simpanan")
    app.register_blueprint(pinjaman_bp, url_prefix="/pinjaman")
    app.register_blueprint(angsuran_bp, url_prefix="/angsuran")
    app.register_blueprint(kas_bp, url_prefix="/kas")
    app.register_blueprint(laporan_bp, url_prefix="/laporan")
    app.register_blueprint(excel_io_bp, url_prefix="/excel")
    app.register_blueprint(notifications_bp, url_prefix="/notifications")


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def page_not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(_error):
        return render_template("errors/500.html"), 500


def _register_root_routes(app: Flask) -> None:
    @app.get("/static/<path:filename>")
    def static_file(filename: str):
        if filename.startswith("uploads/"):
            upload_root = Path(current_app.config["UPLOAD_FOLDER"])
            if not upload_root.is_absolute():
                upload_root = Path(current_app.root_path).parent / upload_root
            return send_from_directory(upload_root, filename[len("uploads/") :])

        static_root = Path(current_app.root_path).parent / "public" / "static"
        return send_from_directory(static_root, filename)

    @app.get("/")
    def index():
        return redirect(url_for("dashboard.index"))

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "koperasi-simpan-pinjam"}, 200
