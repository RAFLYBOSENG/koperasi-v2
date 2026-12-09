"""Modul 7: Model Kas Koperasi (Pemasukan dan Pengeluaran)."""

from app.extensions import db
from app.models.base import TimestampMixin


class CashTransaction(TimestampMixin, db.Model):
    __tablename__ = "cash_transactions"

    id = db.Column(db.Integer, primary_key=True)
    voucher_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    transaction_date = db.Column(db.Date, nullable=False, index=True)
    # Jenis arus kas: income (pemasukan) | expense (pengeluaran)
    flow_type = db.Column(db.String(16), nullable=False, index=True)
    category = db.Column(db.String(64), nullable=False)
    amount = db.Column(db.Numeric(15, 2), nullable=False)
    description = db.Column(db.Text, nullable=True)
    reference_module = db.Column(db.String(32), nullable=True)  # savings | loan | installment | manual
    reference_id = db.Column(db.Integer, nullable=True)
    recorded_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    recorder = db.relationship("User", foreign_keys=[recorded_by])
