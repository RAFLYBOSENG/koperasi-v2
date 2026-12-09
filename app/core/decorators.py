"""Decorator keamanan dan kontrol akses berbasis 3 role (superadmin, ketua, anggota)."""

from __future__ import annotations

from functools import wraps
from flask import abort
from flask_login import current_user, login_required


def normalize_role(role: str | None) -> str:
    """Normalisasi role lama ('admin') menjadi 'superadmin'."""
    if role == "admin":
        return "superadmin"
    return (role or "").strip().lower()


def role_required(*allowed_roles: str):
    """Membatasi akses route hanya untuk role tertentu (superadmin selalu memiliki akses penuh)."""
    normalized_allowed = {normalize_role(r) for r in allowed_roles}

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped_view(*args, **kwargs):
            if not getattr(current_user, "is_active", False):
                abort(403)
            user_role = normalize_role(getattr(current_user, "role", ""))
            if user_role == "superadmin":
                return view_func(*args, **kwargs)
            if user_role not in normalized_allowed:
                abort(403)
            return view_func(*args, **kwargs)

        return wrapped_view

    return decorator
