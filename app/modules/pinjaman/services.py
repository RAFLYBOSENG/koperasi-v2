"""Service layer Modul 5: Master Produk Pinjaman & Alur Pengajuan hingga Pencairan."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import func

from app.core.utils import format_rupiah, generate_code, parse_date, parse_decimal
from app.extensions import db
from app.models.anggota import Member
from app.models.pinjaman import (
    LoanAnalysis,
    LoanApplication,
    LoanDisbursement,
    LoanProduct,
    LoanStatus,
)
from app.modules.angsuran.services import InstallmentService
from app.modules.kas.services import CashflowService

LEGACY_LOAN_PRODUCT_CODES = ("REGULER", "USAHA", "DARURAT")

DEFAULT_LOAN_PRODUCTS = [
    {
        "code": "JANGKA_PENDEK",
        "name": "Pinjaman Jangka Pendek",
        "description": "Pinjaman jangka pendek tenor 1-12 bulan dengan bunga 1,5% per bulan (Flat).",
        "interest_rate": Decimal("1.50"),
        "interest_method": "flat",
        "min_amount": Decimal("500000.00"),
        "max_amount": Decimal("50000000.00"),
        "min_tenor": 1,
        "max_tenor": 12,
        "admin_fee_percent": Decimal("1.00"),
        "late_penalty_percent": Decimal("0.50"),
        "is_active": True,
    },
    {
        "code": "JANGKA_PANJANG_24",
        "name": "Pinjaman Jangka Panjang",
        "description": "Pinjaman jangka panjang tenor 13-24 bulan dengan bunga 0,80% per bulan (Flat).",
        "interest_rate": Decimal("0.80"),
        "interest_method": "flat",
        "min_amount": Decimal("1000000.00"),
        "max_amount": Decimal("150000000.00"),
        "min_tenor": 13,
        "max_tenor": 24,
        "admin_fee_percent": Decimal("1.00"),
        "late_penalty_percent": Decimal("0.50"),
        "is_active": True,
    },
    {
        "code": "JANGKA_PANJANG_120",
        "name": "Pinjaman Jangka Panjang",
        "description": "Pinjaman jangka panjang tenor 25-120 bulan dengan bunga 0,75% per bulan (Flat).",
        "interest_rate": Decimal("0.75"),
        "interest_method": "flat",
        "min_amount": Decimal("2000000.00"),
        "max_amount": Decimal("500000000.00"),
        "min_tenor": 25,
        "max_tenor": 120,
        "admin_fee_percent": Decimal("1.00"),
        "late_penalty_percent": Decimal("0.50"),
        "is_active": True,
    },
    {
        "code": "SOLUSI_CEPAT",
        "name": "Solusi Cepat",
        "description": "Pinjaman kilat tenor 1-2 bulan dengan bunga 2% per bulan (Flat).",
        "interest_rate": Decimal("2.00"),
        "interest_method": "flat",
        "min_amount": Decimal("250000.00"),
        "max_amount": Decimal("25000000.00"),
        "min_tenor": 1,
        "max_tenor": 2,
        "admin_fee_percent": Decimal("0.50"),
        "late_penalty_percent": Decimal("0.50"),
        "is_active": True,
    },
    {
        "code": "MODAL_BISNIS",
        "name": "Modal Bisnis",
        "description": "Pinjaman modal usaha sampai 120 bulan dengan bunga 0,5% per bulan (Flat).",
        "interest_rate": Decimal("0.50"),
        "interest_method": "flat",
        "min_amount": Decimal("1000000.00"),
        "max_amount": Decimal("500000000.00"),
        "min_tenor": 1,
        "max_tenor": 120,
        "admin_fee_percent": Decimal("1.00"),
        "late_penalty_percent": Decimal("0.50"),
        "is_active": True,
    },
]


class LoanProductService:
    """Pengelolaan Master Produk Pinjaman (plafon, tenor, suku bunga, biaya admin, denda)."""

    def sync_default_products(self) -> list[LoanProduct]:
        """Sinkronisasi 5 produk pinjaman standar dan menonaktifkan/menghapus produk dummy lama."""
        for legacy_code in LEGACY_LOAN_PRODUCT_CODES:
            legacy = LoanProduct.query.filter_by(code=legacy_code).first()
            if legacy:
                if legacy.applications.count() == 0:
                    db.session.delete(legacy)
                else:
                    legacy.is_active = False

        synced: list[LoanProduct] = []
        for item in DEFAULT_LOAN_PRODUCTS:
            existing = LoanProduct.query.filter_by(code=item["code"]).first()
            if existing:
                existing.name = item["name"]
                existing.description = item["description"]
                existing.interest_rate = item["interest_rate"]
                existing.interest_method = item["interest_method"]
                existing.min_tenor = item["min_tenor"]
                existing.max_tenor = item["max_tenor"]
                existing.is_active = True
                synced.append(existing)
            else:
                new_prod = LoanProduct(**item)
                db.session.add(new_prod)
                synced.append(new_prod)

        db.session.commit()
        return synced

    def list_products(self, active_only: bool = False) -> list[LoanProduct]:
        query = LoanProduct.query
        if active_only:
            query = query.filter(LoanProduct.is_active.is_(True))
        return query.order_by(LoanProduct.id.asc()).all()

    def create_product(self, payload: dict) -> LoanProduct:
        code = (payload.get("code") or "").strip().upper().replace(" ", "_")
        name = (payload.get("name") or "").strip()
        description = (payload.get("description") or "").strip() or None
        interest_rate = parse_decimal(payload.get("interest_rate"), default=Decimal("1.50"))
        interest_method = (payload.get("interest_method") or "flat").strip().lower()
        min_amount = parse_decimal(payload.get("min_amount"), default=Decimal("500000.00"))
        max_amount = parse_decimal(payload.get("max_amount"), default=Decimal("50000000.00"))
        min_tenor = int(payload.get("min_tenor") or 1)
        max_tenor = int(payload.get("max_tenor") or 120)
        admin_fee_percent = parse_decimal(payload.get("admin_fee_percent"), default=Decimal("1.00"))
        late_penalty_percent = parse_decimal(
            payload.get("late_penalty_percent"), default=Decimal("0.50")
        )

        if not code or not name:
            raise ValueError("Kode dan nama produk pinjaman wajib diisi.")
        if LoanProduct.query.filter(func.upper(LoanProduct.code) == code).first():
            raise ValueError(f"Kode produk pinjaman '{code}' sudah ada.")
        if interest_method != "flat":
            raise ValueError("Sistem bunga pinjaman hanya menggunakan metode flat.")
        if interest_rate < Decimal("0.00") or admin_fee_percent < Decimal("0.00") or late_penalty_percent < Decimal("0.00"):
            raise ValueError("Suku bunga, biaya admin, dan denda tidak boleh negatif.")
        if min_amount <= Decimal("0.00") or max_amount < min_amount:
            raise ValueError("Plafon minimal harus > 0 dan tidak melebihi plafon maksimal.")
        if min_tenor < 1 or max_tenor < min_tenor:
            raise ValueError("Tenor minimal harus >= 1 bulan dan tidak melebihi tenor maksimal.")

        product = LoanProduct(
            code=code,
            name=name,
            description=description,
            interest_rate=interest_rate,
            interest_method=interest_method,
            min_amount=min_amount,
            max_amount=max_amount,
            min_tenor=min_tenor,
            max_tenor=max_tenor,
            admin_fee_percent=admin_fee_percent,
            late_penalty_percent=late_penalty_percent,
            is_active=True,
        )
        db.session.add(product)
        db.session.commit()
        return product

    def update_product(self, product_id: int, payload: dict) -> LoanProduct:
        product = db.session.get(LoanProduct, product_id)
        if not product:
            raise ValueError("Master produk pinjaman tidak ditemukan.")

        name = (payload.get("name") or product.name).strip()
        interest_rate = parse_decimal(payload.get("interest_rate"), default=product.interest_rate)
        interest_method = (payload.get("interest_method") or "flat").strip().lower()
        min_amount = parse_decimal(payload.get("min_amount"), default=product.min_amount)
        max_amount = parse_decimal(payload.get("max_amount"), default=product.max_amount)
        min_tenor = int(payload.get("min_tenor") or product.min_tenor)
        max_tenor = int(payload.get("max_tenor") or product.max_tenor)
        admin_fee_percent = parse_decimal(
            payload.get("admin_fee_percent"), default=product.admin_fee_percent
        )
        late_penalty_percent = parse_decimal(
            payload.get("late_penalty_percent"), default=product.late_penalty_percent
        )

        if not name:
            raise ValueError("Nama produk pinjaman wajib diisi.")
        if interest_method != "flat":
            raise ValueError("Sistem bunga pinjaman hanya menggunakan metode flat.")
        if min_amount <= Decimal("0.00") or max_amount < min_amount:
            raise ValueError("Plafon minimal harus > 0 dan tidak melebihi plafon maksimal.")
        if min_tenor < 1 or max_tenor < min_tenor:
            raise ValueError("Tenor minimal harus >= 1 dan tidak melebihi tenor maksimal.")

        product.name = name
        product.description = (payload.get("description") or "").strip() or None
        product.interest_rate = interest_rate
        product.interest_method = interest_method
        product.min_amount = min_amount
        product.max_amount = max_amount
        product.min_tenor = min_tenor
        product.max_tenor = max_tenor
        product.admin_fee_percent = admin_fee_percent
        product.late_penalty_percent = late_penalty_percent
        db.session.commit()
        return product

    def toggle_active(self, product_id: int) -> LoanProduct:
        product = db.session.get(LoanProduct, product_id)
        if not product:
            raise ValueError("Master produk pinjaman tidak ditemukan.")
        product.is_active = not product.is_active
        db.session.commit()
        return product


class LoanService:
    """Menangani workflow pinjaman: pengajuan -> pemeriksaan -> analisis -> persetujuan -> pencairan."""

    def __init__(self) -> None:
        self.installment_service = InstallmentService()
        self.cashflow_service = CashflowService()

    def _next_loan_number(self, app_date: date) -> str:
        seq = LoanApplication.query.count() + 1
        code = generate_code("PNJ", seq, app_date)
        while LoanApplication.query.filter_by(loan_number=code).first():
            seq += 1
            code = generate_code("PNJ", seq, app_date)
        return code

    def list_loans(
        self,
        status: str | None = None,
        member_id: int | None = None,
    ) -> list[LoanApplication]:
        query = LoanApplication.query
        if status:
            query = query.filter(LoanApplication.status == status)
        if member_id:
            query = query.filter(LoanApplication.member_id == member_id)
        return query.order_by(LoanApplication.application_date.desc(), LoanApplication.id.desc()).all()

    def submit_application(self, payload: dict) -> LoanApplication:
        member_id = int(payload.get("member_id") or 0)
        member = db.session.get(Member, member_id)
        if not member:
            raise ValueError("Anggota tidak ditemukan.")
        if not member.is_active:
            raise ValueError("Anggota berstatus nonaktif tidak dapat mengajukan pinjaman.")

        principal = parse_decimal(payload.get("principal_amount"))
        tenor = int(payload.get("tenor_months") or 0)
        app_date = parse_date(payload.get("application_date"), default=date.today())
        purpose = (payload.get("purpose") or "").strip() or None

        if principal <= Decimal("0.00"):
            raise ValueError("Nominal pengajuan pinjaman harus lebih dari 0.")
        if tenor < 1:
            raise ValueError("Tenor pinjaman minimal 1 bulan.")

        product_id = payload.get("loan_product_id")
        product = None
        if product_id:
            product = db.session.get(LoanProduct, int(product_id))
            if not product or not product.is_active:
                raise ValueError("Produk pinjaman tidak ditemukan atau sedang nonaktif.")

            # Jika produk memiliki beberapa tier tenor dengan nama sama (mis. Pinjaman Jangka Panjang 13-24 vs 25-120),
            # otomatis sesuaikan ke tier produk yang cocok dengan tenor pengajuan.
            if tenor < product.min_tenor or tenor > product.max_tenor:
                sibling_tier = (
                    LoanProduct.query.filter(
                        LoanProduct.is_active.is_(True),
                        func.lower(LoanProduct.name) == product.name.lower(),
                        LoanProduct.min_tenor <= tenor,
                        LoanProduct.max_tenor >= tenor,
                    )
                    .order_by(LoanProduct.min_tenor.asc())
                    .first()
                )
                if sibling_tier:
                    product = sibling_tier
                else:
                    raise ValueError(
                        f"Tenor untuk {product.name} ({product.tenor_display}) harus antara "
                        f"{product.min_tenor} s/d {product.max_tenor} bulan."
                    )

            if principal < Decimal(str(product.min_amount)) or principal > Decimal(str(product.max_amount)):
                raise ValueError(
                    f"Nominal pinjaman untuk {product.name} harus antara "
                    f"{format_rupiah(product.min_amount)} s/d {format_rupiah(product.max_amount)}."
                )

        if product:
            # Gunakan bunga dan sistem bunga resmi dari Master Produk Pinjaman
            interest_rate = Decimal(str(product.interest_rate))
            interest_method = "flat"
            admin_fee_pct = Decimal(str(product.admin_fee_percent))
        else:
            interest_rate = parse_decimal(payload.get("interest_rate"), default=Decimal("1.50"))
            if interest_rate < Decimal("0.00"):
                raise ValueError("Suku bunga tidak boleh negatif.")
            interest_method = "flat"
            admin_fee_pct = Decimal("0.00")

        admin_fee = (principal * admin_fee_pct / Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        loan = LoanApplication(
            loan_number=self._next_loan_number(app_date),
            member_id=member.id,
            loan_product_id=product.id if product else None,
            principal_amount=principal,
            interest_rate=interest_rate,
            interest_method=interest_method,
            admin_fee=admin_fee,
            tenor_months=tenor,
            purpose=purpose,
            application_date=app_date,
            status=LoanStatus.SUBMITTED,
        )
        db.session.add(loan)
        db.session.commit()
        return loan

    def verify_application(self, loan_id: int, checker_id: int) -> LoanApplication:
        loan = db.session.get(LoanApplication, loan_id)
        if not loan:
            raise ValueError("Pengajuan pinjaman tidak ditemukan.")
        if loan.status != LoanStatus.SUBMITTED:
            raise ValueError("Hanya pengajuan berstatus 'Diajukan' yang dapat diperiksa.")

        loan.checked_by = checker_id
        loan.status = LoanStatus.VERIFIED
        db.session.commit()
        return loan

    def save_analysis(
        self, loan_id: int, analyst_id: int, analysis_data: dict
    ) -> LoanAnalysis:
        loan = db.session.get(LoanApplication, loan_id)
        if not loan:
            raise ValueError("Pengajuan pinjaman tidak ditemukan.")
        if loan.status not in (LoanStatus.SUBMITTED, LoanStatus.VERIFIED, LoanStatus.ANALYZED):
            raise ValueError("Pinjaman pada tahap ini tidak dapat dianalisis lagi.")

        recommendation = (analysis_data.get("recommendation") or "").strip().lower()
        if recommendation not in ("layak", "tidak_layak", "catatan"):
            raise ValueError("Rekomendasi analisis harus 'layak', 'tidak_layak', atau 'catatan'.")

        monthly_income = parse_decimal(analysis_data.get("monthly_income"), default=Decimal("0.00"))
        existing_debt = parse_decimal(analysis_data.get("existing_debt"), default=Decimal("0.00"))
        notes = (analysis_data.get("notes") or "").strip() or None

        analysis = loan.analysis
        if not analysis:
            analysis = LoanAnalysis(
                loan_id=loan.id,
                analyst_id=analyst_id,
                monthly_income=monthly_income,
                existing_debt=existing_debt,
                recommendation=recommendation,
                notes=notes,
            )
            db.session.add(analysis)
        else:
            analysis.analyst_id = analyst_id
            analysis.monthly_income = monthly_income
            analysis.existing_debt = existing_debt
            analysis.recommendation = recommendation
            analysis.notes = notes

        loan.status = LoanStatus.ANALYZED
        db.session.commit()
        return analysis

    def approve_or_reject(
        self,
        loan_id: int,
        approver_id: int,
        approved: bool,
        decision_notes: str | None = None,
    ) -> LoanApplication:
        loan = db.session.get(LoanApplication, loan_id)
        if not loan:
            raise ValueError("Pengajuan pinjaman tidak ditemukan.")
        if loan.status not in (LoanStatus.SUBMITTED, LoanStatus.VERIFIED, LoanStatus.ANALYZED):
            raise ValueError("Pinjaman pada tahap ini sudah diputuskan atau telah dicairkan.")

        loan.approved_by = approver_id
        loan.approved_at = datetime.now(timezone.utc)
        loan.decision_notes = (decision_notes or "").strip() or None
        loan.status = LoanStatus.APPROVED if approved else LoanStatus.REJECTED
        db.session.commit()
        return loan

    def disburse(
        self, loan_id: int, disburser_id: int, disbursement_data: dict
    ) -> LoanDisbursement:
        loan = db.session.get(LoanApplication, loan_id)
        if not loan:
            raise ValueError("Pengajuan pinjaman tidak ditemukan.")
        if loan.status != LoanStatus.APPROVED:
            raise ValueError("Hanya pinjaman berstatus 'Disetujui' yang dapat dicairkan.")
        if loan.disbursement:
            raise ValueError("Pinjaman ini sudah pernah dicairkan.")

        disb_date = parse_date(disbursement_data.get("disbursement_date"), default=date.today())
        method = (disbursement_data.get("disbursement_method") or "transfer").strip().lower()
        if method not in ("transfer", "cash"):
            raise ValueError("Metode pencairan harus 'transfer' atau 'cash'.")

        default_net = Decimal(str(loan.principal_amount)) - Decimal(str(loan.admin_fee or 0))
        raw_amount = disbursement_data.get("disbursed_amount")
        disbursed_amount = (
            parse_decimal(raw_amount)
            if raw_amount not in (None, "")
            else Decimal(str(loan.principal_amount))
        )
        if disbursed_amount <= Decimal("0.00"):
            raise ValueError("Nominal pencairan harus lebih dari 0.")

        ref_no = (disbursement_data.get("reference_number") or "").strip() or f"CAIR-{loan.loan_number}"

        disbursement = LoanDisbursement(
            loan_id=loan.id,
            disbursed_by=disburser_id,
            disbursement_date=disb_date,
            disbursement_method=method,
            disbursed_amount=disbursed_amount,
            reference_number=ref_no,
        )
        db.session.add(disbursement)
        loan.status = LoanStatus.DISBURSED
        db.session.flush()

        # Otomatis buat jadwal angsuran (Modul 6)
        self.installment_service.generate_schedule(loan.id, start_date=disb_date, commit=False)

        # Catat kas keluar pencairan pinjaman (Modul 7)
        self.cashflow_service.record_expense(
            {
                "transaction_date": disb_date,
                "category": "Pencairan Pinjaman",
                "amount": disbursed_amount,
                "description": f"Pencairan {loan.loan_number} - {loan.member.full_name} ({method})",
                "reference_module": "loan",
                "reference_id": loan.id,
            },
            recorded_by=disburser_id,
            commit=False,
        )

        # Catat pendapatan biaya admin pinjaman jika ada
        admin_fee = Decimal(str(loan.admin_fee or 0))
        if admin_fee > Decimal("0.00"):
            self.cashflow_service.record_income(
                {
                    "transaction_date": disb_date,
                    "category": "Biaya Admin Pinjaman",
                    "amount": admin_fee,
                    "description": f"Biaya admin {loan.loan_number} - {loan.member.full_name}",
                    "reference_module": "loan",
                    "reference_id": loan.id,
                },
                recorded_by=disburser_id,
                commit=False,
            )

        db.session.commit()
        return disbursement
