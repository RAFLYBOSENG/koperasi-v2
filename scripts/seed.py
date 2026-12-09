"""Skrip seeder & sinkronisasi: 3 Role (superadmin, ketua, anggota), master simpanan, dan master pinjaman."""

from decimal import Decimal
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from sqlalchemy import func
from app import create_app
from app.extensions import db
from app.models.anggota import Member
from app.models.angsuran import InstallmentPayment
from app.models.kas import CashTransaction
from app.models.pinjaman import LoanAnalysis, LoanApplication, LoanDisbursement
from app.models.simpanan import SavingsTransaction, SavingsType
from app.models.user import PasswordResetToken, User, UserRole
from app.modules.pinjaman.services import LoanProductService


DEFAULT_USERS = [
    ("admin", "admin@koperasi.com", "Superadmin Koperasi", UserRole.SUPERADMIN, "Admin@123"),
    ("ketua", "ketua@koperasi.com", "Ketua Koperasi", UserRole.KETUA, "Ketua@123"),
]

DEFAULT_SAVINGS_TYPES = [
    {
        "code": "pokok",
        "name": "Simpanan Pokok",
        "description": "Simpanan wajib sekali saat pendaftaran anggota baru.",
        "default_amount": Decimal("100000.00"),
        "is_withdrawable": False,
        "is_mandatory": True,
        "is_active": True,
    },
    {
        "code": "wajib",
        "name": "Simpanan Wajib",
        "description": "Simpanan rutin bulanan setiap anggota koperasi.",
        "default_amount": Decimal("50000.00"),
        "is_withdrawable": False,
        "is_mandatory": True,
        "is_active": True,
    },
    {
        "code": "sukarela",
        "name": "Simpanan Sukarela",
        "description": "Simpanan fleksibel yang dapat disetor dan ditarik sewaktu-waktu.",
        "default_amount": Decimal("0.00"),
        "is_withdrawable": True,
        "is_mandatory": False,
        "is_active": True,
    },
]


def _is_user_referenced(user_id: int) -> bool:
    return any(
        [
            Member.query.filter_by(user_id=user_id).first() is not None,
            SavingsTransaction.query.filter_by(validated_by=user_id).first() is not None,
            LoanApplication.query.filter(
                (LoanApplication.checked_by == user_id) | (LoanApplication.approved_by == user_id)
            ).first()
            is not None,
            LoanAnalysis.query.filter_by(analyst_id=user_id).first() is not None,
            LoanDisbursement.query.filter_by(disbursed_by=user_id).first() is not None,
            InstallmentPayment.query.filter_by(validated_by=user_id).first() is not None,
            CashTransaction.query.filter_by(recorded_by=user_id).first() is not None,
            PasswordResetToken.query.filter_by(user_id=user_id).first() is not None,
        ]
    )


def sync_roles_and_member_accounts() -> None:
    """Migrasi role lama ke 3 role (superadmin, ketua, anggota) & buatkan akun bagi anggota yang belum terhubung."""
    # 1. Konversi 'admin' lama -> 'superadmin', dan bersihkan role lama (bendahara/analis/petugas)
    for user in User.query.all():
        if user.role == "admin":
            user.role = UserRole.SUPERADMIN
        elif user.role not in UserRole.ALL:
            if not _is_user_referenced(user.id):
                db.session.delete(user)
            else:
                user.role = UserRole.KETUA
                user.is_active = False
    db.session.flush()

    # 2. Pastikan setiap Member memiliki akun login (role='anggota')
    for member in Member.query.filter(Member.user_id.is_(None)).all():
        existing_user = None
        if member.email:
            existing_user = User.query.filter(
                func.lower(User.email) == member.email.lower()
            ).first()

        if existing_user and not existing_user.member_profile and existing_user.role == UserRole.ANGGOTA:
            member.user_id = existing_user.id
            continue

        base_uname = (
            member.email.split("@")[0].strip().lower()
            if member.email
            else member.member_number.lower()
        )
        username = base_uname
        if User.query.filter(func.lower(User.username) == username).first():
            username = member.member_number.lower()

        user_email = member.email or f"{username}@anggota.koperasi.local"
        if User.query.filter(func.lower(User.email) == user_email).first():
            user_email = f"{member.member_number.lower()}@anggota.koperasi.local"

        new_user = User(
            username=username,
            email=user_email,
            full_name=member.full_name,
            role=UserRole.ANGGOTA,
            is_active=member.is_active,
        )
        new_user.set_password("Anggota@123")
        db.session.add(new_user)
        db.session.flush()
        member.user_id = new_user.id

    db.session.commit()


def seed_master_defaults() -> None:
    """Seed idempotent master jenis simpanan dan 5 master produk pinjaman standar."""
    for item in DEFAULT_SAVINGS_TYPES:
        if not SavingsType.query.filter_by(code=item["code"]).first():
            db.session.add(SavingsType(**item))
    db.session.commit()

    LoanProductService().sync_default_products()


def seed_default_users() -> None:
    """Seed idempotent akun user awal (superadmin & ketua)."""
    for username, email, full_name, role, password in DEFAULT_USERS:
        existing = User.query.filter_by(username=username).first()
        if not existing:
            user = User(
                username=username,
                email=email,
                full_name=full_name,
                role=role,
                is_active=True,
            )
            user.set_password(password)
            db.session.add(user)
        elif existing.role == "admin":
            existing.role = UserRole.SUPERADMIN
    db.session.commit()


def seed_all() -> None:
    app = create_app()
    with app.app_context():
        db.create_all()
        seed_default_users()
        seed_master_defaults()
        sync_roles_and_member_accounts()
        print("Sinkronisasi selesai: 3 role (superadmin, ketua, anggota), master simpanan & pinjaman, serta akun anggota siap.")


if __name__ == "__main__":
    seed_all()
