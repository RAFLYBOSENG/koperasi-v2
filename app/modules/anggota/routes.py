"""Routes Modul 3: Data Anggota & Profil Mandiri Anggota."""

from decimal import Decimal
from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.core.decorators import role_required
from app.extensions import db
from app.models.pinjaman import LoanApplication
from app.models.user import UserRole
from app.modules.anggota import anggota_bp
from app.modules.anggota.services import MemberService

member_service = MemberService()
STAFF_ROLES = (UserRole.SUPERADMIN, UserRole.KETUA)


@anggota_bp.get("/")
@role_required(*STAFF_ROLES)
def index():
    search = request.args.get("q", "").strip()
    status = request.args.get("status", "all").strip()
    members = member_service.list_members(search=search or None, status=status)
    return render_template(
        "anggota/index.html",
        members=members,
        search=search,
        status=status,
    )


@anggota_bp.route("/profil", methods=["GET", "POST"])
@login_required
def profil_saya():
    """Halaman Data Pribadi untuk role Anggota (termasuk ganti kontak & password)."""
    member = current_user.member_profile
    if not member:
        if current_user.role in (UserRole.SUPERADMIN, "admin", UserRole.KETUA):
            return redirect(url_for("anggota.index"))
        abort(404)

    if request.method == "POST":
        phone = (request.form.get("phone") or "").strip() or None
        address = (request.form.get("address") or "").strip() or None
        new_password = request.form.get("new_password") or ""
        try:
            member.phone = phone
            member.address = address
            if new_password != "":
                if len(new_password) < 6:
                    raise ValueError("Password baru minimal 6 karakter.")
                current_user.set_password(new_password)
            db.session.commit()
            flash("Data pribadi Anda berhasil diperbarui.", "success")
            return redirect(url_for("anggota.profil_saya"))
        except ValueError as exc:
            flash(str(exc), "danger")

    accounts = member.savings_accounts.all()
    total_savings = sum((acc.balance or Decimal("0.00")) for acc in accounts)
    loans = member.loans.order_by(LoanApplication.id.desc()).all()
    return render_template(
        "anggota/detail_anggota.html",
        member=member,
        accounts=accounts,
        total_savings=total_savings,
        loans=loans,
        is_own_profile=True,
    )


@anggota_bp.route("/tambah", methods=["GET", "POST"])
@role_required(*STAFF_ROLES)
def tambah():
    if request.method == "POST":
        try:
            member = member_service.create_member(
                {
                    "member_number": request.form.get("member_number"),
                    "nik": request.form.get("nik"),
                    "full_name": request.form.get("full_name"),
                    "email": request.form.get("email"),
                    "phone": request.form.get("phone"),
                    "address": request.form.get("address"),
                    "join_date": request.form.get("join_date"),
                    "create_user_account": request.form.get("create_user_account") == "on",
                    "account_username": request.form.get("account_username"),
                    "account_password": request.form.get("account_password"),
                },
                ktp_file=request.files.get("ktp_photo"),
            )
            if member.user:
                flash(
                    f"Anggota '{member.full_name}' berhasil didaftarkan. "
                    f"Akun login siap digunakan (Username: {member.user.username} / Email: {member.user.email}).",
                    "success",
                )
            else:
                flash(f"Anggota '{member.full_name}' ({member.member_number}) berhasil didaftarkan.", "success")
            return redirect(url_for("anggota.detail", member_id=member.id))
        except ValueError as exc:
            flash(str(exc), "danger")

    return render_template("anggota/form_anggota.html", member=None)


@anggota_bp.route("/<int:member_id>", methods=["GET"])
@login_required
def detail(member_id: int):
    if current_user.role == UserRole.ANGGOTA:
        if not current_user.member_profile or current_user.member_profile.id != member_id:
            abort(403)

    member = member_service.get_member(member_id)
    if not member:
        abort(404)

    accounts = member.savings_accounts.all()
    total_savings = sum((acc.balance or Decimal("0.00")) for acc in accounts)
    loans = member.loans.order_by(LoanApplication.id.desc()).all()

    return render_template(
        "anggota/detail_anggota.html",
        member=member,
        accounts=accounts,
        total_savings=total_savings,
        loans=loans,
        is_own_profile=(current_user.role == UserRole.ANGGOTA),
    )


@anggota_bp.route("/<int:member_id>/ubah", methods=["GET", "POST"])
@role_required(*STAFF_ROLES)
def ubah(member_id: int):
    member = member_service.get_member(member_id)
    if not member:
        abort(404)

    if request.method == "POST":
        try:
            updated = member_service.update_member(
                member_id,
                {
                    "nik": request.form.get("nik"),
                    "full_name": request.form.get("full_name"),
                    "email": request.form.get("email"),
                    "phone": request.form.get("phone"),
                    "address": request.form.get("address"),
                    "join_date": request.form.get("join_date"),
                    "create_user_account": request.form.get("create_user_account") == "on",
                    "account_username": request.form.get("account_username"),
                    "account_password": request.form.get("account_password"),
                },
                ktp_file=request.files.get("ktp_photo"),
            )
            flash(
                f"Data anggota berhasil diperbarui"
                + (f" (Username login: {updated.user.username})." if updated.user else "."),
                "success",
            )
            return redirect(url_for("anggota.detail", member_id=member.id))
        except ValueError as exc:
            flash(str(exc), "danger")

    return render_template("anggota/form_anggota.html", member=member)


@anggota_bp.post("/<int:member_id>/nonaktifkan")
@role_required(*STAFF_ROLES)
def nonaktifkan(member_id: int):
    try:
        member = member_service.deactivate_member(member_id)
        flash(f"Anggota '{member.full_name}' berhasil dinonaktifkan.", "warning")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("anggota.index"))


@anggota_bp.post("/<int:member_id>/aktifkan")
@role_required(*STAFF_ROLES)
def aktifkan(member_id: int):
    try:
        member = member_service.activate_member(member_id)
        flash(f"Anggota '{member.full_name}' berhasil diaktifkan kembali.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("anggota.index"))
