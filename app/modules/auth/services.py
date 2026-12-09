"""Service layer Modul 1: Autentikasi, reset password, dan manajemen 3 role user."""

from __future__ import annotations

import secrets
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import func, or_

from app.core.utils import generate_code
from app.extensions import db
from app.models.anggota import Member
from app.models.simpanan import SavingsAccount, SavingsType
from app.models.user import PasswordResetToken, User, UserRole


class AuthService:
    """Menangani logika bisnis login, reset password, dan pengelolaan 3 role (superadmin, ketua, anggota)."""

    def _normalize_role(self, raw_role: str | None) -> str:
        role = (raw_role or UserRole.ANGGOTA).strip().lower()
        if role == "admin":
            return UserRole.SUPERADMIN
        return role

    def _ensure_member_profile_for_user(self, user: User, nik: str | None = None) -> Member:
        """Pastikan setiap akun dengan role 'anggota' otomatis terhubung dengan data Member."""
        if user.member_profile:
            return user.member_profile

        # Cek apakah sudah ada data Member dengan email yang sama namun belum punya user_id
        existing_member = None
        if user.email:
            existing_member = Member.query.filter(
                func.lower(Member.email) == user.email.lower(),
                Member.user_id.is_(None),
            ).first()

        if existing_member:
            existing_member.user_id = user.id
            return existing_member

        today = date.today()
        seq = Member.query.count() + 1
        member_number = generate_code("ANG", seq, today)
        while Member.query.filter_by(member_number=member_number).first():
            seq += 1
            member_number = generate_code("ANG", seq, today)

        member_nik = (nik or "").strip()
        if not member_nik:
            member_nik = f"3200{user.id:012d}"
            while Member.query.filter_by(nik=member_nik).first():
                seq += 1
                member_nik = f"3200{user.id:06d}{seq:06d}"

        member = Member(
            member_number=member_number,
            nik=member_nik,
            full_name=user.full_name,
            email=user.email,
            join_date=today,
            is_active=user.is_active,
            user_id=user.id,
        )
        db.session.add(member)
        db.session.flush()

        active_types = SavingsType.query.filter_by(is_active=True).all()
        codes = [st.code for st in active_types] or ["pokok", "wajib", "sukarela"]
        type_map = {st.code: st.id for st in active_types}
        for code in codes:
            db.session.add(
                SavingsAccount(
                    member_id=member.id,
                    savings_type_id=type_map.get(code),
                    savings_type=code,
                    balance=Decimal("0.00"),
                )
            )
        return member

    def authenticate(self, username_or_email: str, password: str) -> User:
        identifier = (username_or_email or "").strip().lower()
        if not identifier or not password:
            raise ValueError("Username/email dan password wajib diisi.")

        user = User.query.filter(
            or_(
                func.lower(User.username) == identifier,
                func.lower(User.email) == identifier,
            )
        ).first()

        # Izinkan juga anggota login menggunakan Nomor Anggota atau Email pada tabel Member
        if not user:
            member = Member.query.filter(
                or_(
                    func.lower(Member.member_number) == identifier,
                    func.lower(Member.email) == identifier,
                )
            ).first()
            if member and member.user:
                user = member.user

        if not user or not user.check_password(password):
            raise ValueError("Username/email atau password tidak sesuai.")

        if not user.is_active:
            raise ValueError("Akun Anda sedang nonaktif. Hubungi administrator koperasi.")

        if user.role == UserRole.ANGGOTA and not user.member_profile:
            self._ensure_member_profile_for_user(user)
            db.session.commit()

        # Normalisasi otomatis jika masih tersimpan 'admin' lama
        if user.role == "admin":
            user.role = UserRole.SUPERADMIN
            db.session.commit()

        return user

    def list_users(self, role: str | None = None, search: str | None = None) -> list[User]:
        query = User.query
        if role:
            norm_role = self._normalize_role(role)
            if norm_role in UserRole.ALL:
                if norm_role == UserRole.SUPERADMIN:
                    query = query.filter(User.role.in_([UserRole.SUPERADMIN, "admin"]))
                else:
                    query = query.filter(User.role == norm_role)
        if search:
            pattern = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    User.username.ilike(pattern),
                    User.full_name.ilike(pattern),
                    User.email.ilike(pattern),
                )
            )
        return query.order_by(User.id.asc()).all()

    def create_user(self, payload: dict) -> User:
        username = (payload.get("username") or "").strip().lower()
        email = (payload.get("email") or "").strip().lower()
        full_name = (payload.get("full_name") or "").strip()
        role = self._normalize_role(payload.get("role"))
        password = payload.get("password") or ""
        is_active = bool(payload.get("is_active", True))

        if not username or not email or not full_name:
            raise ValueError("Username, email, dan nama lengkap wajib diisi.")
        if len(password) < 6:
            raise ValueError("Password minimal terdiri dari 6 karakter.")
        if role not in UserRole.ALL:
            raise ValueError(f"Role '{role}' tidak valid. Gunakan: superadmin, ketua, atau anggota.")

        if User.query.filter(func.lower(User.username) == username).first():
            raise ValueError(f"Username '{username}' sudah digunakan.")
        if User.query.filter(func.lower(User.email) == email).first():
            raise ValueError(f"Email '{email}' sudah digunakan.")

        user = User(
            username=username,
            email=email,
            full_name=full_name,
            role=role,
            is_active=is_active,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.flush()

        if role == UserRole.ANGGOTA:
            self._ensure_member_profile_for_user(user, nik=payload.get("nik"))

        db.session.commit()
        return user

    def update_user(self, user_id: int, payload: dict, acting_user_id: int | None = None) -> User:
        user = db.session.get(User, user_id)
        if not user:
            raise ValueError("User tidak ditemukan.")

        email = (payload.get("email") or user.email).strip().lower()
        full_name = (payload.get("full_name") or user.full_name).strip()
        role = self._normalize_role(payload.get("role") or user.role)
        new_password = payload.get("password") or ""

        if not email or not full_name:
            raise ValueError("Email dan nama lengkap wajib diisi.")
        if role not in UserRole.ALL:
            raise ValueError(f"Role '{role}' tidak valid.")

        dup_email = User.query.filter(func.lower(User.email) == email, User.id != user.id).first()
        if dup_email:
            raise ValueError(f"Email '{email}' sudah digunakan oleh user lain.")

        current_norm_role = self._normalize_role(user.role)
        if current_norm_role == UserRole.SUPERADMIN and role != UserRole.SUPERADMIN:
            active_admins = User.query.filter(
                User.role.in_([UserRole.SUPERADMIN, "admin"]),
                User.is_active.is_(True),
            ).count()
            if active_admins <= 1:
                raise ValueError("Tidak dapat mengubah role satu-satunya superadmin aktif.")

        if acting_user_id and user.id == acting_user_id and role != current_norm_role:
            raise ValueError("Anda tidak dapat mengubah role akun Anda sendiri.")

        user.email = email
        user.full_name = full_name
        user.role = role

        if new_password != "":
            if len(new_password) < 6:
                raise ValueError("Password baru minimal 6 karakter.")
            user.set_password(new_password)

        if role == UserRole.ANGGOTA:
            self._ensure_member_profile_for_user(user)
        if user.member_profile:
            user.member_profile.full_name = full_name
            user.member_profile.email = email

        db.session.commit()
        return user

    def set_user_active_status(
        self, user_id: int, is_active: bool, acting_user_id: int | None = None
    ) -> User:
        user = db.session.get(User, user_id)
        if not user:
            raise ValueError("User tidak ditemukan.")

        if acting_user_id and user.id == acting_user_id and not is_active:
            raise ValueError("Anda tidak dapat menonaktifkan akun Anda sendiri.")

        if not is_active and self._normalize_role(user.role) == UserRole.SUPERADMIN and user.is_active:
            active_admins = User.query.filter(
                User.role.in_([UserRole.SUPERADMIN, "admin"]),
                User.is_active.is_(True),
            ).count()
            if active_admins <= 1:
                raise ValueError("Tidak dapat menonaktifkan satu-satunya superadmin aktif.")

        user.is_active = bool(is_active)
        if user.member_profile:
            user.member_profile.is_active = bool(is_active)
        db.session.commit()
        return user

    def create_reset_token(self, email: str) -> PasswordResetToken:
        normalized_email = (email or "").strip().lower()
        user = User.query.filter(func.lower(User.email) == normalized_email).first()
        if not user:
            raise ValueError("Email tidak terdaftar pada sistem.")
        if not user.is_active:
            raise ValueError("Akun sedang nonaktif dan tidak dapat mereset password.")

        token_str = secrets.token_urlsafe(32)
        reset_record = PasswordResetToken(
            user_id=user.id,
            token=token_str,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
            is_used=False,
        )
        db.session.add(reset_record)
        db.session.commit()
        return reset_record

    def reset_password(self, token: str, new_password: str) -> User:
        clean_token = (token or "").strip()
        if not clean_token:
            raise ValueError("Token reset password wajib diisi.")
        if len(new_password or "") < 6:
            raise ValueError("Password baru minimal terdiri dari 6 karakter.")

        record = PasswordResetToken.query.filter_by(token=clean_token, is_used=False).first()
        if not record:
            raise ValueError("Token reset password tidak valid atau sudah digunakan.")

        expires_at = record.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at < datetime.now(timezone.utc):
            raise ValueError("Token reset password sudah kedaluwarsa.")

        user = record.user
        user.set_password(new_password)
        record.is_used = True
        db.session.commit()
        return user
