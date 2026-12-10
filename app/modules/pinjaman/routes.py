"""Routes Modul 5: Master pinjaman, pengajuan, persetujuan, dan pencairan."""

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.core.decorators import role_required
from app.extensions import db
from app.models.anggota import Member
from app.models.angsuran import InstallmentSchedule
from app.models.pinjaman import LoanApplication, LoanProduct, LoanStatus
from app.models.user import UserRole
from app.modules.pinjaman import pinjaman_bp
from app.modules.pinjaman.services import LoanProductService, LoanService

loan_product_service = LoanProductService()
loan_service = LoanService()

MASTER_ROLES = (UserRole.SUPERADMIN, UserRole.KETUA)
APPLY_ROLES = (UserRole.SUPERADMIN, UserRole.KETUA, UserRole.ANGGOTA)
APPROVE_ROLES = (UserRole.SUPERADMIN, UserRole.KETUA)
DISBURSE_ROLES = (UserRole.SUPERADMIN, UserRole.KETUA)


@pinjaman_bp.get("/")
@login_required
def index():
    status_filter = request.args.get("status", "").strip()
    member_id = request.args.get("member_id", type=int)

    if current_user.role == UserRole.ANGGOTA:
        member_id = current_user.member_profile.id if current_user.member_profile else -1

    loans = loan_service.list_loans(status=status_filter or None, member_id=member_id)
    active_members = Member.query.filter_by(is_active=True).order_by(Member.full_name.asc()).all()
    if not LoanProduct.query.filter_by(code="JANGKA_PENDEK").first():
        loan_product_service.sync_default_products()
    products = loan_product_service.list_products(active_only=True)

    base_q = LoanApplication.query
    if member_id:
        base_q = base_q.filter_by(member_id=member_id)

    counts = {
        "submitted": base_q.filter_by(status=LoanStatus.SUBMITTED).count(),
        "verified": base_q.filter_by(status=LoanStatus.VERIFIED).count(),
        "analyzed": base_q.filter_by(status=LoanStatus.ANALYZED).count(),
        "approved": base_q.filter_by(status=LoanStatus.APPROVED).count(),
        "disbursed": base_q.filter_by(status=LoanStatus.DISBURSED).count(),
        "paid_off": base_q.filter_by(status=LoanStatus.PAID_OFF).count(),
    }

    return render_template(
        "pinjaman/index.html",
        loans=loans,
        active_members=active_members,
        products=products,
        status_filter=status_filter,
        counts=counts,
    )


@pinjaman_bp.get("/produk")
@login_required
def produk():
    if not LoanProduct.query.filter_by(code="JANGKA_PENDEK").first():
        loan_product_service.sync_default_products()
    products = loan_product_service.list_products(active_only=True)
    return render_template("pinjaman/produk.html", products=products)


@pinjaman_bp.route("/master", methods=["GET", "POST"])
@role_required(*MASTER_ROLES)
def master():
    if request.method == "POST":
        action = request.form.get("form_action", "create")
        try:
            payload = {
                "code": request.form.get("code"),
                "name": request.form.get("name"),
                "description": request.form.get("description"),
                "interest_rate": request.form.get("interest_rate"),
                "interest_method": request.form.get("interest_method"),
                "min_amount": request.form.get("min_amount"),
                "max_amount": request.form.get("max_amount"),
                "min_tenor": request.form.get("min_tenor"),
                "max_tenor": request.form.get("max_tenor"),
                "admin_fee_percent": request.form.get("admin_fee_percent"),
                "late_penalty_percent": request.form.get("late_penalty_percent"),
            }
            if action == "edit":
                product_id = int(request.form.get("product_id", "0"))
                loan_product_service.update_product(product_id, payload)
                flash("Master produk pinjaman berhasil diperbarui.", "success")
            else:
                loan_product_service.create_product(payload)
                flash("Master produk pinjaman baru berhasil ditambahkan.", "success")
            return redirect(url_for("pinjaman.master"))
        except ValueError as exc:
            flash(str(exc), "danger")

    edit_id = request.args.get("edit", type=int)
    edit_product = db.session.get(LoanProduct, edit_id) if edit_id else None
    if not LoanProduct.query.filter_by(code="JANGKA_PENDEK").first():
        loan_product_service.sync_default_products()
    products = loan_product_service.list_products(active_only=False)
    return render_template("pinjaman/master_pinjaman.html", products=products, edit_product=edit_product)


@pinjaman_bp.post("/master/sinkron")
@role_required(*MASTER_ROLES)
def sync_default_master():
    synced = loan_product_service.sync_default_products()
    flash(f"{len(synced)} skema produk pinjaman standar berhasil disinkronkan.", "success")
    return redirect(url_for("pinjaman.master"))


@pinjaman_bp.post("/master/<int:product_id>/toggle")
@role_required(*MASTER_ROLES)
def toggle_master(product_id: int):
    try:
        item = loan_product_service.toggle_active(product_id)
        status_text = "diaktifkan" if item.is_active else "dinonaktifkan"
        flash(f"Produk pinjaman '{item.name}' berhasil {status_text}.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("pinjaman.master"))


@pinjaman_bp.route("/ajukan", methods=["GET", "POST"])
@role_required(*APPLY_ROLES)
def ajukan():
    if request.method == "POST":
        try:
            member_id = request.form.get("member_id")
            if current_user.role == UserRole.ANGGOTA:
                if not current_user.member_profile:
                    raise ValueError("Akun Anda belum terhubung ke profil anggota.")
                member_id = current_user.member_profile.id

            loan = loan_service.submit_application(
                {
                    "member_id": member_id,
                    "loan_product_id": request.form.get("loan_product_id") or None,
                    "principal_amount": request.form.get("principal_amount"),
                    "interest_rate": request.form.get("interest_rate"),
                    "tenor_months": request.form.get("tenor_months"),
                    "application_date": request.form.get("application_date"),
                    "purpose": request.form.get("purpose"),
                }
            )
            flash(f"Pengajuan pinjaman {loan.loan_number} berhasil dibuat.", "success")
            return redirect(url_for("pinjaman.detail", loan_id=loan.id))
        except ValueError as exc:
            flash(str(exc), "danger")
    return redirect(url_for("pinjaman.index"))


@pinjaman_bp.get("/<int:loan_id>")
@login_required
def detail(loan_id: int):
    loan = db.session.get(LoanApplication, loan_id)
    if not loan:
        abort(404)
    if current_user.role == UserRole.ANGGOTA:
        if not current_user.member_profile or loan.member_id != current_user.member_profile.id:
            abort(403)

    schedules = (
        InstallmentSchedule.query.filter_by(loan_id=loan.id)
        .order_by(InstallmentSchedule.installment_number.asc())
        .all()
    )
    return render_template("pinjaman/detail_pinjaman.html", loan=loan, schedules=schedules)


@pinjaman_bp.post("/<int:loan_id>/verifikasi")
@role_required(*APPROVE_ROLES)
def verifikasi(loan_id: int):
    try:
        loan = loan_service.verify_application(loan_id, current_user.id)
        flash(f"Berkas pengajuan {loan.loan_number} telah diverifikasi.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("pinjaman.detail", loan_id=loan_id))


@pinjaman_bp.route("/<int:loan_id>/analisis", methods=["GET", "POST"])
@role_required(*APPROVE_ROLES)
def analisis(loan_id: int):
    if request.method == "POST":
        try:
            loan_service.save_analysis(
                loan_id,
                current_user.id,
                {
                    "monthly_income": request.form.get("monthly_income"),
                    "existing_debt": request.form.get("existing_debt"),
                    "recommendation": request.form.get("recommendation"),
                    "notes": request.form.get("notes"),
                },
            )
            flash("Hasil analisis kelayakan pinjaman berhasil disimpan.", "success")
        except ValueError as exc:
            flash(str(exc), "danger")
    return redirect(url_for("pinjaman.detail", loan_id=loan_id))


@pinjaman_bp.post("/<int:loan_id>/persetujuan")
@role_required(*APPROVE_ROLES)
def persetujuan(loan_id: int):
    decision = request.form.get("decision", "approve").strip().lower()
    notes = request.form.get("decision_notes")
    try:
        loan = loan_service.approve_or_reject(
            loan_id,
            current_user.id,
            approved=(decision == "approve"),
            decision_notes=notes,
        )
        msg = "disetujui" if loan.status == LoanStatus.APPROVED else "ditolak"
        flash(f"Pengajuan pinjaman {loan.loan_number} berhasil {msg}.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("pinjaman.detail", loan_id=loan_id))


@pinjaman_bp.post("/<int:loan_id>/cairkan")
@role_required(*DISBURSE_ROLES)
def cairkan(loan_id: int):
    try:
        disbursement = loan_service.disburse(
            loan_id,
            current_user.id,
            {
                "disbursement_date": request.form.get("disbursement_date"),
                "disbursement_method": request.form.get("disbursement_method"),
                "disbursed_amount": request.form.get("disbursed_amount"),
                "reference_number": request.form.get("reference_number"),
            },
        )
        flash(
            f"Pinjaman berhasil dicairkan ({disbursement.reference_number}). Jadwal angsuran & kas keluar otomatis dibuat.",
            "success",
        )
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("pinjaman.detail", loan_id=loan_id))
