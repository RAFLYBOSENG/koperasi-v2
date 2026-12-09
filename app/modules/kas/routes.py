"""Routes Modul 7: Pemasukan dan pengeluaran kas koperasi."""

from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.core.decorators import role_required
from app.core.utils import parse_date
from app.models.user import UserRole
from app.modules.kas import kas_bp
from app.modules.kas.services import CashflowService

cashflow_service = CashflowService()
CASH_ROLES = (UserRole.SUPERADMIN, UserRole.KETUA)


@kas_bp.get("/")
@role_required(*CASH_ROLES)
def index():
    flow_type = request.args.get("flow_type", "").strip()
    start_raw = request.args.get("start_date", "").strip()
    end_raw = request.args.get("end_date", "").strip()

    start_date = parse_date(start_raw) if start_raw else None
    end_date = parse_date(end_raw) if end_raw else None

    entries = cashflow_service.list_transactions(
        flow_type=flow_type or None,
        start_date=start_date,
        end_date=end_date,
    )
    totals = cashflow_service.get_totals(start_date=start_date, end_date=end_date)

    return render_template(
        "kas/index.html",
        entries=entries,
        totals=totals,
        flow_type=flow_type,
        start_date=start_raw,
        end_date=end_raw,
    )


@kas_bp.route("/catat", methods=["GET", "POST"])
@role_required(*CASH_ROLES)
def catat():
    if request.method == "POST":
        flow_type = request.form.get("flow_type", "income").strip().lower()
        payload = {
            "transaction_date": request.form.get("transaction_date"),
            "category": request.form.get("category"),
            "amount": request.form.get("amount"),
            "description": request.form.get("description"),
            "reference_module": "manual",
        }
        try:
            if flow_type == "expense":
                entry = cashflow_service.record_expense(payload, recorded_by=current_user.id)
            else:
                entry = cashflow_service.record_income(payload, recorded_by=current_user.id)
            flash(f"Mutasi kas {entry.voucher_number} berhasil dicatat.", "success")
        except ValueError as exc:
            flash(str(exc), "danger")
    return redirect(url_for("kas.index"))
