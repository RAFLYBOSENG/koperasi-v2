"""Routes Modul 4: Master simpanan, setoran, penarikan, saldo, dan validasi transaksi."""

from decimal import Decimal
from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.core.decorators import role_required
from app.extensions import db
from app.models.anggota import Member
from app.models.simpanan import SavingsAccount, SavingsType
from app.models.user import UserRole
from app.modules.simpanan import simpanan_bp
from app.modules.simpanan.services import SavingsMasterService, SavingsService

savings_master_service = SavingsMasterService()
savings_service = SavingsService()

MASTER_ROLES = (UserRole.SUPERADMIN, UserRole.KETUA)
TX_INPUT_ROLES = (UserRole.SUPERADMIN, UserRole.KETUA, UserRole.ANGGOTA)
VALIDATOR_ROLES = (UserRole.SUPERADMIN, UserRole.KETUA)


@simpanan_bp.get("/")
@login_required
def index():
    member_id = request.args.get("member_id", type=int)
    status = request.args.get("status", "").strip()
    savings_type = request.args.get("savings_type", "").strip()

    if current_user.role == UserRole.ANGGOTA:
        member_id = current_user.member_profile.id if current_user.member_profile else -1
    if status or savings_type:
        return redirect(
            url_for(
                "simpanan.riwayat",
                member_id=member_id if current_user.role != UserRole.ANGGOTA else None,
                status=status,
                savings_type=savings_type,
            )
        )

    active_members = Member.query.filter_by(is_active=True).order_by(Member.full_name.asc()).all()
    savings_types = savings_master_service.list_types(active_only=True)

    accounts_q = SavingsAccount.query.join(Member)
    if member_id:
        accounts_q = accounts_q.filter(SavingsAccount.member_id == member_id)
    accounts = accounts_q.order_by(Member.full_name.asc(), SavingsAccount.savings_type.asc()).all()

    if current_user.role == UserRole.ANGGOTA:
        master_map = {st.code: st.name for st in SavingsType.query.all()}
        summary_by_type = [
            {
                "code": acc.savings_type,
                "name": master_map.get(acc.savings_type, acc.savings_type.title()),
                "account_count": 1,
                "total_balance": Decimal(str(acc.balance or 0)),
            }
            for acc in accounts
        ]
    else:
        summary_by_type = savings_service.get_summary_by_type()

    total_all_savings = sum((item["total_balance"] for item in summary_by_type), Decimal("0.00"))

    return render_template(
        "simpanan/index.html",
        accounts=accounts,
        active_members=active_members,
        savings_types=savings_types,
        summary_by_type=summary_by_type,
        total_all_savings=total_all_savings,
        selected_member_id=member_id,
    )


@simpanan_bp.get("/riwayat")
@login_required
def riwayat():
    member_id = request.args.get("member_id", type=int)
    if current_user.role == UserRole.ANGGOTA:
        member_id = current_user.member_profile.id if current_user.member_profile else -1

    status = request.args.get("status", "").strip()
    savings_type = request.args.get("savings_type", "").strip()
    transactions = savings_service.list_transactions(
        member_id=member_id,
        status=status or None,
        savings_type=savings_type or None,
    )
    return render_template(
        "simpanan/riwayat.html",
        transactions=transactions,
        active_members=Member.query.filter_by(is_active=True).order_by(Member.full_name.asc()).all(),
        savings_types=savings_master_service.list_types(active_only=True),
        selected_member_id=member_id,
        selected_status=status,
        selected_type=savings_type,
    )


@simpanan_bp.get("/rekening")
@login_required
def rekening():
    member_id = request.args.get("member_id", type=int)
    if current_user.role == UserRole.ANGGOTA:
        member_id = current_user.member_profile.id if current_user.member_profile else -1

    accounts_q = SavingsAccount.query.join(Member)
    if member_id:
        accounts_q = accounts_q.filter(SavingsAccount.member_id == member_id)
    accounts = accounts_q.order_by(Member.full_name.asc(), SavingsAccount.savings_type.asc()).all()
    return render_template(
        "simpanan/rekening.html",
        accounts=accounts,
    )


@simpanan_bp.route("/master", methods=["GET", "POST"])
@role_required(*MASTER_ROLES)
def master():
    if request.method == "POST":
        action = request.form.get("form_action", "create")
        try:
            if action == "edit":
                type_id = int(request.form.get("type_id", "0"))
                savings_master_service.update_type(
                    type_id,
                    {
                        "name": request.form.get("name"),
                        "description": request.form.get("description"),
                        "default_amount": request.form.get("default_amount"),
                        "is_withdrawable": request.form.get("is_withdrawable") == "on",
                        "is_mandatory": request.form.get("is_mandatory") == "on",
                    },
                )
                flash("Master jenis simpanan berhasil diperbarui.", "success")
            else:
                savings_master_service.create_type(
                    {
                        "code": request.form.get("code"),
                        "name": request.form.get("name"),
                        "description": request.form.get("description"),
                        "default_amount": request.form.get("default_amount"),
                        "is_withdrawable": request.form.get("is_withdrawable") == "on",
                        "is_mandatory": request.form.get("is_mandatory") == "on",
                    }
                )
                flash("Master jenis simpanan baru berhasil ditambahkan.", "success")
            return redirect(url_for("simpanan.master"))
        except ValueError as exc:
            flash(str(exc), "danger")

    edit_id = request.args.get("edit", type=int)
    edit_item = db.session.get(SavingsType, edit_id) if edit_id else None
    types_list = savings_master_service.list_types(active_only=False)
    return render_template("simpanan/master_simpanan.html", savings_types=types_list, edit_item=edit_item)


@simpanan_bp.post("/master/<int:type_id>/toggle")
@role_required(*MASTER_ROLES)
def toggle_master(type_id: int):
    try:
        item = savings_master_service.toggle_active(type_id)
        status_text = "diaktifkan" if item.is_active else "dinonaktifkan"
        flash(f"Jenis simpanan '{item.name}' berhasil {status_text}.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("simpanan.master"))


@simpanan_bp.route("/setor", methods=["GET", "POST"])
@role_required(*TX_INPUT_ROLES)
def setor():
    if request.method == "POST":
        try:
            member_id = request.form.get("member_id")
            if current_user.role == UserRole.ANGGOTA:
                if not current_user.member_profile:
                    raise ValueError("Akun Anda belum terhubung ke profil anggota.")
                member_id = current_user.member_profile.id

            tx = savings_service.record_deposit(
                {
                    "member_id": member_id,
                    "savings_type": request.form.get("savings_type"),
                    "payment_method": request.form.get("payment_method"),
                    "amount": request.form.get("amount"),
                    "transaction_date": request.form.get("transaction_date"),
                    "notes": request.form.get("notes"),
                },
                proof_file=request.files.get("proof_file"),
            )
            can_validate = current_user.role in (UserRole.SUPERADMIN, "admin", UserRole.KETUA)
            if request.form.get("auto_validate") == "on" and can_validate:
                savings_service.validate_transaction(tx.id, current_user.id, "approved")
                flash(
                    f"Setoran {tx.reference_code} berhasil dicatat dan langsung divalidasi.",
                    "success",
                )
            else:
                flash(
                    f"Setoran {tx.reference_code} berhasil diajukan (menunggu validasi Ketua/Superadmin).",
                    "success",
                )
        except ValueError as exc:
            flash(str(exc), "danger")
    return redirect(url_for("simpanan.index"))


@simpanan_bp.route("/tarik", methods=["GET", "POST"])
@role_required(*TX_INPUT_ROLES)
def tarik():
    if request.method == "POST":
        try:
            member_id = request.form.get("member_id")
            if current_user.role == UserRole.ANGGOTA:
                if not current_user.member_profile:
                    raise ValueError("Akun Anda belum terhubung ke profil anggota.")
                member_id = current_user.member_profile.id

            tx = savings_service.record_withdrawal(
                {
                    "member_id": member_id,
                    "savings_type": request.form.get("savings_type"),
                    "payment_method": request.form.get("payment_method"),
                    "amount": request.form.get("amount"),
                    "transaction_date": request.form.get("transaction_date"),
                    "notes": request.form.get("notes"),
                }
            )
            can_validate = current_user.role in (UserRole.SUPERADMIN, "admin", UserRole.KETUA)
            if request.form.get("auto_validate") == "on" and can_validate:
                savings_service.validate_transaction(tx.id, current_user.id, "approved")
                flash(
                    f"Penarikan {tx.reference_code} berhasil dicatat dan langsung divalidasi.",
                    "success",
                )
            else:
                flash(
                    f"Pengajuan penarikan {tx.reference_code} berhasil dikirim (menunggu validasi Ketua/Superadmin).",
                    "success",
                )
        except ValueError as exc:
            flash(str(exc), "danger")
    return redirect(url_for("simpanan.index"))


@simpanan_bp.post("/<int:transaction_id>/validasi")
@role_required(*VALIDATOR_ROLES)
def validasi(transaction_id: int):
    decision = request.form.get("decision", "approved").strip().lower()
    try:
        tx = savings_service.validate_transaction(transaction_id, current_user.id, decision)
        label = "disetujui" if decision == "approved" else "ditolak"
        flash(f"Transaksi {tx.reference_code} berhasil {label}.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("simpanan.index"))
