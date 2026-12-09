"""Routes Modul 8: Laporan anggota, simpanan, pinjaman, angsuran, tunggakan, kas, dan SHU."""

from datetime import date
from flask import abort, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.core.decorators import role_required
from app.core.utils import parse_date
from app.models.user import UserRole
from app.modules.laporan import laporan_bp
from app.modules.laporan.services import ReportService

report_service = ReportService()
REPORT_ROLES = (UserRole.SUPERADMIN, UserRole.KETUA)

REPORT_ALIASES = {
    "anggota": "anggota",
    "members": "anggota",
    "simpanan": "simpanan",
    "savings": "simpanan",
    "pinjaman": "pinjaman",
    "loans": "pinjaman",
    "angsuran": "angsuran",
    "installments": "angsuran",
    "tunggakan": "tunggakan",
    "arrears": "tunggakan",
    "kas": "kas",
    "cashflow": "kas",
    "shu": "shu",
}


def _render_report(raw_type: str):
    report_type = REPORT_ALIASES.get(raw_type.lower())
    if not report_type:
        abort(404)

    start_raw = request.args.get("start_date", "").strip()
    end_raw = request.args.get("end_date", "").strip()
    status = request.args.get("status", "all").strip()
    fiscal_year = request.args.get("fiscal_year", type=int) or date.today().year

    filters = {
        "start_date": parse_date(start_raw) if start_raw else None,
        "end_date": parse_date(end_raw) if end_raw else None,
        "status": status,
    }

    if report_type == "anggota":
        data = report_service.build_members_report(filters)
    elif report_type == "simpanan":
        data = report_service.build_savings_report(filters)
    elif report_type == "pinjaman":
        data = report_service.build_loans_report(filters)
    elif report_type == "angsuran":
        data = report_service.build_installments_report(filters)
    elif report_type == "tunggakan":
        data = report_service.build_arrears_report(filters)
    elif report_type == "kas":
        data = report_service.build_cashflow_report(filters)
    else:
        data = report_service.calculate_shu_report(fiscal_year)

    return render_template(
        "laporan/index.html",
        report_type=report_type,
        data=data,
        start_date=start_raw,
        end_date=end_raw,
        status=status,
        fiscal_year=fiscal_year,
    )


@laporan_bp.get("/")
@role_required(*REPORT_ROLES)
def index():
    return _render_report("anggota")


@laporan_bp.get("/shu-saya")
@login_required
def shu_saya():
    """Halaman Estimasi SHU Pribadi untuk Anggota."""
    fiscal_year = request.args.get("fiscal_year", type=int) or date.today().year
    if not current_user.member_profile:
        if current_user.role in (UserRole.SUPERADMIN, "admin", UserRole.KETUA):
            return redirect(url_for("laporan.lihat", jenis_laporan="shu", fiscal_year=fiscal_year))
        abort(404)

    shu_data = report_service.calculate_member_shu(current_user.member_profile.id, fiscal_year)
    return render_template(
        "laporan/shu_saya.html",
        member=current_user.member_profile,
        shu=shu_data,
        fiscal_year=fiscal_year,
    )


@laporan_bp.get("/<string:jenis_laporan>")
@role_required(*REPORT_ROLES)
def lihat(jenis_laporan: str):
    return _render_report(jenis_laporan)
