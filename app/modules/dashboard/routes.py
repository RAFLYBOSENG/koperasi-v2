"""Routes Modul 2: Dashboard ringkasan anggota, simpanan, pinjaman, angsuran, tunggakan, kas, SHU."""

from flask import abort, render_template
from flask_login import current_user, login_required

from app.models.user import UserRole
from app.modules.dashboard import dashboard_bp
from app.modules.dashboard.services import DashboardService


@dashboard_bp.get("/")
@login_required
def index():
    svc = DashboardService()
    if current_user.role == UserRole.ANGGOTA:
        if not current_user.member_profile:
            abort(403)
        member_summary = svc.get_member_summary(current_user.member_profile)
        return render_template("dashboard/dashboard_anggota.html", data=member_summary)

    summary = svc.get_summary_metrics()
    return render_template("dashboard/index.html", summary=summary)
