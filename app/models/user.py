"""Modul 1: Model User, Role, dan Token Reset Password."""

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager
from app.models.base import TimestampMixin


class UserRole:
    SUPERADMIN = "superadmin"
    KETUA = "ketua"
    ANGGOTA = "anggota"

    # Alias kompatibilitas
    ADMIN = SUPERADMIN

    ALL = (SUPERADMIN, KETUA, ANGGOTA)

    LABELS = {
        SUPERADMIN: "Superadmin (Akses Penuh)",
        KETUA: "Ketua (Persetujuan, Keuangan, Kas, Laporan & SHU)",
        ANGGOTA: "Anggota (Layanan Mandiri)",
    }


class User(UserMixin, TimestampMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(32), nullable=False, default=UserRole.ANGGOTA)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)


class PasswordResetToken(TimestampMixin, db.Model):
    __tablename__ = "password_reset_tokens"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    token = db.Column(db.String(128), unique=True, nullable=False, index=True)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    is_used = db.Column(db.Boolean, nullable=False, default=False)

    user = db.relationship("User", backref=db.backref("reset_tokens", lazy="dynamic"))


@login_manager.user_loader
def load_user(user_id: str) -> User | None:
    return db.session.get(User, int(user_id))
