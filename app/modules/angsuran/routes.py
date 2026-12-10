"""Routes Modul 6: Jadwal cicilan, pembayaran, unggah bukti bayar, dan validasi."""

from decimal import Decimal
from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.core.decorators import role_required
from app.extensions import db
from app.models.anggota import Member
from app.models.angsuran import InstallmentSchedule
from app.models.pinjaman import LoanApplication, LoanStatus
from app.models.user import UserRole
from app.modules.angsuran import angsuran_bp
from app.modules.angsuran.services import InstallmentService

installment_service = InstallmentService()
PAY_ROLES = (UserRole.SUPERADMIN, UserRole.KETUA, UserRole.ANGGOTA)
VALIDATOR_ROLES = (UserRole.SUPERADMIN, UserRole.KETUA)


@angsuran_bp.get("/")
@login_required
def index():
    loan_id = request.args.get("loan_id", type=int)
    member_id = request.args.get("member_id", type=int)
    status = request.args.get("status", "").strip()

    if current_user.role == UserRole.ANGGOTA:
        member_id = current_user.member_profile.id if current_user.member_profile else -1

    schedules = installment_service.list_schedules(
        loan_id=loan_id,
        member_id=member_id,
        status=status or None,
    )
    payments = installment_service.list_payments(member_id=member_id)
    paid_map = {sch.id: installment_service.get_paid_amount(sch.id) for sch in schedules}

    active_loans_q = LoanApplication.query.filter(
        LoanApplication.status.in_([LoanStatus.DISBURSED, LoanStatus.PAID_OFF])
    )
    if member_id:
        active_loans_q = active_loans_q.filter(LoanApplication.member_id == member_id)
    active_loans = active_loans_q.order_by(LoanApplication.id.desc()).all()

    members = Member.query.order_by(Member.full_name.asc()).all()

    total_unpaid = sum(
        (
            max(Decimal("0.00"), Decimal(str(s.total_due)) - paid_map.get(s.id, Decimal("0.00")))
            for s in schedules
            if s.status != "paid"
        ),
        Decimal("0.00"),
    )
    overdue_count = sum(1 for s in schedules if s.status == "overdue")
    pending_payments_count = sum(1 for p in payments if p.validation_status == "pending")

    return render_template(
        "angsuran/index.html",
        schedules=schedules,
        payments=payments,
        paid_map=paid_map,
        active_loans=active_loans,
        members=members,
        selected_loan_id=loan_id,
        selected_member_id=member_id,
        selected_status=status,
        total_unpaid=total_unpaid,
        overdue_count=overdue_count,
        pending_payments_count=pending_payments_count,
    )


@angsuran_bp.get("/riwayat")
@login_required
def riwayat():
    member_id = None
    if current_user.role == UserRole.ANGGOTA:
        member_id = current_user.member_profile.id if current_user.member_profile else -1

    status = request.args.get("status", "").strip()
    payments = installment_service.list_payments(member_id=member_id, status=status or None)
    return render_template(
        "angsuran/riwayat.html",
        payments=payments,
        selected_status=status,
    )


@angsuran_bp.route("/<int:schedule_id>/bayar", methods=["GET", "POST"])
@role_required(*PAY_ROLES)
def bayar(schedule_id: int):
    schedule = db.session.get(InstallmentSchedule, schedule_id)
    if not schedule:
        abort(404)

    if current_user.role == UserRole.ANGGOTA:
        if not current_user.member_profile or schedule.loan.member_id != current_user.member_profile.id:
            abort(403)

    already_paid = installment_service.get_paid_amount(schedule.id)
    remaining_due = max(Decimal("0.00"), Decimal(str(schedule.total_due)) - already_paid)

    if request.method == "POST":
        try:
            payment = installment_service.submit_payment(
                schedule_id,
                {
                    "payment_date": request.form.get("payment_date"),
                    "amount_paid": request.form.get("amount_paid"),
                    "payment_method": request.form.get("payment_method"),
                },
                proof_file=request.files.get("proof_file"),
            )
            can_validate = current_user.role in (UserRole.SUPERADMIN, "admin", UserRole.KETUA)
            if request.form.get("auto_validate") == "on" and can_validate:
                installment_service.validate_payment(payment.id, current_user.id, "approved")
                flash(
                    f"Pembayaran {payment.receipt_number} berhasil dicatat dan langsung divalidasi.",
                    "success",
                )
            else:
                flash(
                    f"Pembayaran {payment.receipt_number} berhasil dikirim (menunggu validasi Ketua/Superadmin).",
                    "success",
                )
            return redirect(url_for("angsuran.index", loan_id=schedule.loan_id))
        except ValueError as exc:
            flash(str(exc), "danger")

    return render_template(
        "angsuran/bayar_angsuran.html",
        schedule=schedule,
        already_paid=already_paid,
        remaining_due=remaining_due,
    )


@angsuran_bp.post("/pembayaran/<int:payment_id>/validasi")
@role_required(*VALIDATOR_ROLES)
def validasi_pembayaran(payment_id: int):
    decision = request.form.get("decision", "approved").strip().lower()
    try:
        payment = installment_service.validate_payment(payment_id, current_user.id, decision)
        label = "disetujui" if decision == "approved" else "ditolak"
        flash(f"Pembayaran angsuran {payment.receipt_number} berhasil {label}.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("angsuran.index"))
