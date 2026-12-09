"""Routes Modul 1: Login sesuai role, reset password, manajemen status user aktif/nonaktif."""

from urllib.parse import urlparse
from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.core.decorators import role_required
from app.extensions import db
from app.models.user import User, UserRole
from app.modules.auth import auth_bp
from app.modules.auth.services import AuthService

auth_service = AuthService()


def _is_safe_next_url(target: str | None) -> bool:
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.netloc and not parsed.scheme and target.startswith("/")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    if request.method == "POST":
        identifier = request.form.get("username", "")
        password = request.form.get("password", "")
        remember = request.form.get("remember") == "on"
        next_url = request.form.get("next") or request.args.get("next")

        try:
            user = auth_service.authenticate(identifier, password)
            login_user(user, remember=remember)
            flash(f"Selamat datang, {user.full_name} ({user.role.upper()}).", "success")
            if _is_safe_next_url(next_url):
                return redirect(next_url)
            return redirect(url_for("dashboard.index"))
        except ValueError as exc:
            flash(str(exc), "danger")

    return render_template("auth/login.html", next_url=request.args.get("next", ""))


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("Anda telah keluar dari sistem.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    generated_token = None
    active_token = request.args.get("token", "")

    if request.method == "POST":
        action = request.form.get("action", "request")
        try:
            if action == "request":
                email = request.form.get("email", "")
                token_record = auth_service.create_reset_token(email)
                generated_token = token_record.token
                active_token = token_record.token
                flash(
                    "Token reset password berhasil dibuat (berlaku 30 menit). Gunakan token di bawah untuk mengatur password baru.",
                    "success",
                )
            elif action == "confirm":
                token = request.form.get("token", "")
                new_password = request.form.get("new_password", "")
                confirm_password = request.form.get("confirm_password", "")
                if new_password != confirm_password:
                    raise ValueError("Konfirmasi password baru tidak cocok.")
                auth_service.reset_password(token, new_password)
                flash("Password berhasil diperbarui. Silakan login dengan password baru.", "success")
                return redirect(url_for("auth.login"))
        except ValueError as exc:
            flash(str(exc), "danger")

    return render_template(
        "auth/reset_password.html",
        generated_token=generated_token,
        active_token=active_token,
    )


@auth_bp.route("/users", methods=["GET", "POST"])
@role_required(UserRole.SUPERADMIN)
def manage_users():
    if request.method == "POST":
        form_action = request.form.get("form_action", "create")
        try:
            if form_action == "edit":
                user_id = int(request.form.get("user_id", "0"))
                auth_service.update_user(
                    user_id,
                    {
                        "full_name": request.form.get("full_name"),
                        "email": request.form.get("email"),
                        "role": request.form.get("role"),
                        "password": request.form.get("password"),
                    },
                    acting_user_id=current_user.id,
                )
                flash("Data user dan role berhasil diperbarui.", "success")
            else:
                auth_service.create_user(
                    {
                        "username": request.form.get("username"),
                        "email": request.form.get("email"),
                        "full_name": request.form.get("full_name"),
                        "role": request.form.get("role"),
                        "password": request.form.get("password"),
                        "is_active": request.form.get("is_active", "1") == "1",
                    }
                )
                flash("User baru berhasil ditambahkan.", "success")
            return redirect(url_for("auth.manage_users"))
        except ValueError as exc:
            flash(str(exc), "danger")

    role_filter = request.args.get("role", "").strip()
    search_query = request.args.get("q", "").strip()
    users = auth_service.list_users(role=role_filter or None, search=search_query or None)

    edit_id = request.args.get("edit", type=int)
    edit_user = db.session.get(User, edit_id) if edit_id else None

    return render_template(
        "auth/kelola_user.html",
        users=users,
        roles=UserRole.ALL,
        role_filter=role_filter,
        search_query=search_query,
        edit_user=edit_user,
    )


@auth_bp.route("/users/<int:user_id>/toggle-status", methods=["POST"])
@role_required(UserRole.SUPERADMIN)
def toggle_user_status(user_id: int):
    target_user = db.session.get(User, user_id)
    if not target_user:
        flash("User tidak ditemukan.", "danger")
        return redirect(url_for("auth.manage_users"))

    try:
        updated = auth_service.set_user_active_status(
            user_id, not target_user.is_active, acting_user_id=current_user.id
        )
        status_text = "diaktifkan" if updated.is_active else "dinonaktifkan"
        flash(f"User '{updated.username}' berhasil {status_text}.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")

    return redirect(url_for("auth.manage_users"))
