"""Modul 5: Model Master Pinjaman & Alur Pinjaman (Pengajuan, Pemeriksaan, Analisis, Persetujuan, Pencairan)."""

from decimal import Decimal
from app.extensions import db
from app.models.base import TimestampMixin


class LoanStatus:
    SUBMITTED = "submitted"        # Pengajuan
    VERIFIED = "verified"          # Pemeriksaan berkas
    ANALYZED = "analyzed"          # Analisis kelayakan
    APPROVED = "approved"          # Persetujuan
    DISBURSED = "disbursed"        # Pencairan (pinjaman aktif)
    PAID_OFF = "paid_off"          # Lunas
    REJECTED = "rejected"          # Ditolak


class LoanProduct(TimestampMixin, db.Model):
    """Master produk pinjaman koperasi (plafon, tenor, suku bunga, denda, biaya admin)."""

    __tablename__ = "loan_products"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=True)
    interest_rate = db.Column(db.Numeric(5, 2), nullable=False, default=Decimal("1.50"))
    # Nilai efektif dipertahankan untuk data lama; produk baru selalu flat.
    interest_method = db.Column(db.String(20), nullable=False, default="flat")
    min_amount = db.Column(db.Numeric(15, 2), nullable=False, default=Decimal("500000.00"))
    max_amount = db.Column(db.Numeric(15, 2), nullable=False, default=Decimal("50000000.00"))
    min_tenor = db.Column(db.Integer, nullable=False, default=1)
    max_tenor = db.Column(db.Integer, nullable=False, default=120)
    admin_fee_percent = db.Column(db.Numeric(5, 2), nullable=False, default=Decimal("1.00"))
    late_penalty_percent = db.Column(db.Numeric(5, 2), nullable=False, default=Decimal("0.50"))
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    @property
    def tenor_display(self) -> str:
        if self.code == "MODAL_BISNIS" and self.min_tenor == 1:
            return f"Sampai {self.max_tenor} bulan"
        return f"{self.min_tenor}-{self.max_tenor} bulan"

    @property
    def rate_display(self) -> str:
        # Tampilkan format Indonesia (contoh: 1,5% / 0,80% / 0,75% / 2% / 0,5%)
        val = Decimal(str(self.interest_rate))
        s = f"{val:.2f}"
        if s.endswith("00"):
            s = s[:-3]
        elif s.endswith("0") and val in (Decimal("1.50"), Decimal("0.50")):
            s = s[:-1]
        return f"{s.replace('.', ',')}% per bulan"


class LoanApplication(TimestampMixin, db.Model):
    __tablename__ = "loan_applications"

    id = db.Column(db.Integer, primary_key=True)
    loan_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    member_id = db.Column(db.Integer, db.ForeignKey("members.id"), nullable=False, index=True)
    loan_product_id = db.Column(
        db.Integer, db.ForeignKey("loan_products.id"), nullable=True, index=True
    )
    principal_amount = db.Column(db.Numeric(15, 2), nullable=False)
    interest_rate = db.Column(db.Numeric(5, 2), nullable=False, default=Decimal("1.50"))
    # Nilai efektif dipertahankan untuk pinjaman lama; pinjaman baru selalu flat.
    interest_method = db.Column(db.String(20), nullable=False, default="flat")
    admin_fee = db.Column(db.Numeric(15, 2), nullable=False, default=Decimal("0.00"))
    tenor_months = db.Column(db.Integer, nullable=False)
    purpose = db.Column(db.Text, nullable=True)
    application_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(24), nullable=False, default=LoanStatus.SUBMITTED, index=True)
    decision_notes = db.Column(db.Text, nullable=True)

    # Audit tahapan alur pinjaman
    checked_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    approved_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    approved_at = db.Column(db.DateTime(timezone=True), nullable=True)

    member = db.relationship("Member", backref=db.backref("loans", lazy="dynamic"))
    product = db.relationship("LoanProduct", backref=db.backref("applications", lazy="dynamic"))
    checker = db.relationship("User", foreign_keys=[checked_by])
    approver = db.relationship("User", foreign_keys=[approved_by])


class LoanAnalysis(TimestampMixin, db.Model):
    __tablename__ = "loan_analyses"

    id = db.Column(db.Integer, primary_key=True)
    loan_id = db.Column(
        db.Integer, db.ForeignKey("loan_applications.id"), nullable=False, unique=True
    )
    analyst_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    monthly_income = db.Column(db.Numeric(15, 2), nullable=True)
    existing_debt = db.Column(db.Numeric(15, 2), nullable=True)
    recommendation = db.Column(db.String(20), nullable=False)  # layak | tidak_layak | catatan
    notes = db.Column(db.Text, nullable=True)

    loan = db.relationship(
        "LoanApplication", backref=db.backref("analysis", uselist=False)
    )
    analyst = db.relationship("User", foreign_keys=[analyst_id])


class LoanDisbursement(TimestampMixin, db.Model):
    __tablename__ = "loan_disbursements"

    id = db.Column(db.Integer, primary_key=True)
    loan_id = db.Column(
        db.Integer, db.ForeignKey("loan_applications.id"), nullable=False, unique=True
    )
    disbursed_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    disbursement_date = db.Column(db.Date, nullable=False)
    disbursement_method = db.Column(db.String(20), nullable=False)  # transfer | cash
    disbursed_amount = db.Column(db.Numeric(15, 2), nullable=False)
    reference_number = db.Column(db.String(64), nullable=True)

    loan = db.relationship(
        "LoanApplication", backref=db.backref("disbursement", uselist=False)
    )
    disburser = db.relationship("User", foreign_keys=[disbursed_by])
