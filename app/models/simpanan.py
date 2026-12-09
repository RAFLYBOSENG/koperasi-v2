"""Modul 4: Model Master Simpanan & Transaksi Simpanan (Setoran, Penarikan, Saldo, Validasi)."""

from decimal import Decimal
from app.extensions import db
from app.models.base import TimestampMixin


class SavingsType(TimestampMixin, db.Model):
    """Master jenis simpanan koperasi (mis. Pokok, Wajib, Sukarela)."""

    __tablename__ = "savings_types"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=True)
    default_amount = db.Column(db.Numeric(15, 2), nullable=False, default=Decimal("0.00"))
    is_withdrawable = db.Column(db.Boolean, nullable=False, default=True)
    is_mandatory = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class SavingsAccount(TimestampMixin, db.Model):
    __tablename__ = "savings_accounts"
    __table_args__ = (
        db.UniqueConstraint("member_id", "savings_type", name="uq_savings_member_type"),
    )

    id = db.Column(db.Integer, primary_key=True)
    member_id = db.Column(db.Integer, db.ForeignKey("members.id"), nullable=False, index=True)
    savings_type_id = db.Column(
        db.Integer, db.ForeignKey("savings_types.id"), nullable=True, index=True
    )
    # Kode jenis simpanan: pokok | wajib | sukarela | kode master lainnya
    savings_type = db.Column(db.String(32), nullable=False)
    balance = db.Column(db.Numeric(15, 2), nullable=False, default=Decimal("0.00"))

    member = db.relationship("Member", backref=db.backref("savings_accounts", lazy="dynamic"))
    master_type = db.relationship("SavingsType", backref=db.backref("accounts", lazy="dynamic"))


class SavingsTransaction(TimestampMixin, db.Model):
    __tablename__ = "savings_transactions"

    id = db.Column(db.Integer, primary_key=True)
    reference_code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    account_id = db.Column(
        db.Integer, db.ForeignKey("savings_accounts.id"), nullable=False, index=True
    )
    # Jenis transaksi: deposit (setoran) | withdrawal (penarikan)
    transaction_type = db.Column(db.String(20), nullable=False)
    # Metode pembayaran: transfer | cash | autodebit
    payment_method = db.Column(db.String(20), nullable=False)
    amount = db.Column(db.Numeric(15, 2), nullable=False)
    transaction_date = db.Column(db.Date, nullable=False)
    proof_url = db.Column(db.String(512), nullable=True)
    notes = db.Column(db.Text, nullable=True)

    # Status validasi: pending | approved | rejected
    validation_status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    validated_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    validated_at = db.Column(db.DateTime(timezone=True), nullable=True)

    account = db.relationship(
        "SavingsAccount", backref=db.backref("transactions", lazy="dynamic")
    )
    validator = db.relationship("User", foreign_keys=[validated_by])
