"""Modul 6: Model Angsuran (Jadwal Cicilan, Pembayaran, Bukti Bayar, Validasi)."""

from decimal import Decimal
from app.extensions import db
from app.models.base import TimestampMixin


class InstallmentSchedule(TimestampMixin, db.Model):
    __tablename__ = "installment_schedules"

    id = db.Column(db.Integer, primary_key=True)
    loan_id = db.Column(
        db.Integer, db.ForeignKey("loan_applications.id"), nullable=False, index=True
    )
    installment_number = db.Column(db.Integer, nullable=False)
    due_date = db.Column(db.Date, nullable=False, index=True)
    principal_due = db.Column(db.Numeric(15, 2), nullable=False)
    interest_due = db.Column(db.Numeric(15, 2), nullable=False)
    penalty_due = db.Column(db.Numeric(15, 2), nullable=False, default=Decimal("0.00"))
    total_due = db.Column(db.Numeric(15, 2), nullable=False)
    # Status: unpaid | partial | paid | overdue
    status = db.Column(db.String(20), nullable=False, default="unpaid", index=True)

    loan = db.relationship(
        "LoanApplication", backref=db.backref("installment_schedules", lazy="dynamic")
    )


class InstallmentPayment(TimestampMixin, db.Model):
    __tablename__ = "installment_payments"

    id = db.Column(db.Integer, primary_key=True)
    receipt_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    schedule_id = db.Column(
        db.Integer, db.ForeignKey("installment_schedules.id"), nullable=False, index=True
    )
    payment_date = db.Column(db.Date, nullable=False)
    amount_paid = db.Column(db.Numeric(15, 2), nullable=False)
    payment_method = db.Column(db.String(20), nullable=False)  # transfer | cash
    proof_url = db.Column(db.String(512), nullable=True)
    # Status validasi: pending | approved | rejected
    validation_status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    validated_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    validated_at = db.Column(db.DateTime(timezone=True), nullable=True)

    schedule = db.relationship(
        "InstallmentSchedule", backref=db.backref("payments", lazy="dynamic")
    )
    validator = db.relationship("User", foreign_keys=[validated_by])
