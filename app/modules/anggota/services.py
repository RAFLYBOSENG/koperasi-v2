"""Service layer Modul 3: CRUD Data Anggota, Akun Simpanan Awal, & Upload Foto KTP."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from sqlalchemy import func, or_

from app.core.storage import storage_service
from app.core.utils import generate_code, parse_date
from app.extensions import db
from app.models.anggota import Member
from app.models.simpanan import SavingsAccount, SavingsType
from app.models.user import User, UserRole


class MemberService:
    """Menangani pendaftaran, pembaruan, penonaktifan anggota, dan penyimpanan foto KTP."""

    def _next_member_number(self, join_date: date) -> str:
        seq = Member.query.count() + 1
        code = generate_code("ANG", seq, join_date)
        while Member.query.filter_by(member_number=code).first():
            seq += 1
            code = generate_code("ANG", seq, join_date)
        return code

    def _ensure_default_savings_accounts(self, member: Member) -> None:
        active_types = SavingsType.query.filter_by(is_active=True).all()
        if not active_types:
            # Fallback jika master belum di-seed
            for code in ("pokok", "wajib", "sukarela"):
                exists = SavingsAccount.query.filter_by(
                    member_id=member.id, savings_type=code
                ).first()
                if not exists:
                    db.session.add(
                        SavingsAccount(
                            member_id=member.id,
                            savings_type=code,
                            balance=Decimal("0.00"),
                        )
                    )
            return

        for st in active_types:
            exists = SavingsAccount.query.filter_by(
                member_id=member.id, savings_type=st.code
            ).first()
            if not exists:
                db.session.add(
                    SavingsAccount(
                        member_id=member.id,
                        savings_type_id=st.id,
                        savings_type=st.code,
                        balance=Decimal("0.00"),
                    )
                )

    def list_members(self, search: str | None = None, status: str = "all") -> list[Member]:
        query = Member.query
        if status == "active":
            query = query.filter(Member.is_active.is_(True))
        elif status == "inactive":
            query = query.filter(Member.is_active.is_(False))

        if search:
            pattern = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    Member.member_number.ilike(pattern),
                    Member.nik.ilike(pattern),
                    Member.full_name.ilike(pattern),
                    Member.phone.ilike(pattern),
                    Member.email.ilike(pattern),
                )
            )
        return query.order_by(Member.id.desc()).all()

    def get_member(self, member_id: int) -> Member | None:
        return db.session.get(Member, member_id)

    def create_member(self, payload: dict, ktp_file=None) -> Member:
        nik = (payload.get("nik") or "").strip()
        full_name = (payload.get("full_name") or "").strip()
        email = (payload.get("email") or "").strip().lower() or None
        phone = (payload.get("phone") or "").strip() or None
        address = (payload.get("address") or "").strip() or None
        join_date = parse_date(payload.get("join_date"), default=date.today())

        if not nik or not full_name:
            raise ValueError("NIK dan nama lengkap anggota wajib diisi.")
        if Member.query.filter_by(nik=nik).first():
            raise ValueError(f"Anggota dengan NIK '{nik}' sudah terdaftar.")

        ktp_url = None
        if ktp_file and getattr(ktp_file, "filename", ""):
            ktp_url = storage_service.save_file(ktp_file, folder="ktp")

        member_number = (payload.get("member_number") or "").strip() or self._next_member_number(join_date)
        if Member.query.filter_by(member_number=member_number).first():
            raise ValueError(f"Nomor anggota '{member_number}' sudah digunakan.")

        # Buat akun login anggota secara otomatis bila dicentang ATAU bila username/password diisi
        raw_username = (payload.get("account_username") or "").strip().lower()
        raw_password = payload.get("account_password") or ""
        should_create_account = (
            bool(payload.get("create_user_account", True))
            or bool(raw_username)
            or bool(raw_password)
        )

        linked_user_id = None
        if should_create_account:
            default_uname = (email.split("@")[0] if email else member_number).strip().lower()
            username = raw_username or default_uname
            # Pastikan username unik jika berasal dari prefix email
            if not raw_username and User.query.filter(func.lower(User.username) == username).first():
                username = member_number.lower()

            password = raw_password if raw_password != "" else "Anggota@123"
            if len(password) < 6:
                raise ValueError("Password akun anggota minimal 6 karakter.")

            user_email = email or f"{username}@anggota.koperasi.local"
            if User.query.filter(func.lower(User.username) == username).first():
                raise ValueError(f"Username akun '{username}' sudah digunakan.")
            if User.query.filter(func.lower(User.email) == user_email).first():
                raise ValueError(f"Email akun '{user_email}' sudah digunakan.")
            user = User(
                username=username,
                email=user_email,
                full_name=full_name,
                role=UserRole.ANGGOTA,
                is_active=True,
            )
            user.set_password(password)
            db.session.add(user)
            db.session.flush()
            linked_user_id = user.id

        member = Member(
            member_number=member_number,
            nik=nik,
            full_name=full_name,
            email=email,
            phone=phone,
            address=address,
            join_date=join_date,
            ktp_photo_url=ktp_url,
            is_active=True,
            user_id=linked_user_id,
        )
        db.session.add(member)
        db.session.flush()

        self._ensure_default_savings_accounts(member)
        db.session.commit()
        return member

    def update_member(self, member_id: int, payload: dict, ktp_file=None) -> Member:
        member = db.session.get(Member, member_id)
        if not member:
            raise ValueError("Data anggota tidak ditemukan.")

        nik = (payload.get("nik") or member.nik).strip()
        full_name = (payload.get("full_name") or member.full_name).strip()
        email = (payload.get("email") or "").strip().lower() or None
        phone = (payload.get("phone") or "").strip() or None
        address = (payload.get("address") or "").strip() or None
        join_date = parse_date(payload.get("join_date"), default=member.join_date)

        if not nik or not full_name:
            raise ValueError("NIK dan nama lengkap wajib diisi.")

        dup_nik = Member.query.filter(Member.nik == nik, Member.id != member.id).first()
        if dup_nik:
            raise ValueError(f"NIK '{nik}' sudah digunakan oleh anggota lain.")

        if ktp_file and getattr(ktp_file, "filename", ""):
            member.ktp_photo_url = storage_service.save_file(ktp_file, folder="ktp")

        member.nik = nik
        member.full_name = full_name
        member.email = email
        member.phone = phone
        member.address = address
        member.join_date = join_date

        # Kelola / perbarui / buat akun login anggota saat edit data anggota
        raw_username = (payload.get("account_username") or "").strip().lower()
        raw_password = payload.get("account_password") or ""

        if member.user:
            member.user.full_name = full_name
            if email:
                dup_user_email = User.query.filter(
                    func.lower(User.email) == email, User.id != member.user.id
                ).first()
                if dup_user_email:
                    raise ValueError(f"Email '{email}' sudah dipakai akun lain.")
                member.user.email = email
            if raw_username and raw_username != member.user.username:
                dup_uname = User.query.filter(
                    func.lower(User.username) == raw_username, User.id != member.user.id
                ).first()
                if dup_uname:
                    raise ValueError(f"Username '{raw_username}' sudah dipakai akun lain.")
                member.user.username = raw_username
            if raw_password != "":
                if len(raw_password) < 6:
                    raise ValueError("Password baru minimal 6 karakter.")
                member.user.set_password(raw_password)
        elif raw_username or raw_password or payload.get("create_user_account"):
            username = raw_username or (
                email.split("@")[0].lower() if email else member.member_number.lower()
            )
            if User.query.filter(func.lower(User.username) == username).first():
                username = member.member_number.lower()
            if User.query.filter(func.lower(User.username) == username).first():
                raise ValueError(f"Username '{username}' sudah digunakan.")

            user_email = email or f"{username}@anggota.koperasi.local"
            if User.query.filter(func.lower(User.email) == user_email).first():
                raise ValueError(f"Email '{user_email}' sudah digunakan akun lain.")

            password = raw_password if raw_password != "" else "Anggota@123"
            if len(password) < 6:
                raise ValueError("Password akun anggota minimal 6 karakter.")

            new_user = User(
                username=username,
                email=user_email,
                full_name=full_name,
                role=UserRole.ANGGOTA,
                is_active=member.is_active,
            )
            new_user.set_password(password)
            db.session.add(new_user)
            db.session.flush()
            member.user_id = new_user.id

        db.session.commit()
        return member

    def deactivate_member(self, member_id: int) -> Member:
        member = db.session.get(Member, member_id)
        if not member:
            raise ValueError("Data anggota tidak ditemukan.")
        member.is_active = False
        if member.user:
            member.user.is_active = False
        db.session.commit()
        return member

    def activate_member(self, member_id: int) -> Member:
        member = db.session.get(Member, member_id)
        if not member:
            raise ValueError("Data anggota tidak ditemukan.")
        member.is_active = True
        if member.user:
            member.user.is_active = True
        db.session.commit()
        return member
