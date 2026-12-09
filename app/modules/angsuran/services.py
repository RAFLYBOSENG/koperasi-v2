"""Service layer Modul 6: Jadwal Cicilan, Pembayaran, Bukti Bayar, dan Validasi."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import func

from app.core.storage import storage_service
from app.core.utils import add_months, generate_code, parse_date, parse_decimal
from app.extensions import db
from app.models.angsuran import InstallmentPayment, InstallmentSchedule
from app.models.pinjaman import LoanApplication, LoanStatus
from app.modules.kas.services import CashflowService

VALID_PAYMENT_METHODS = ("cash", "transfer")


class InstallmentService:
    """Mengelola generasi jadwal cicilan, input pembayaran, dan validasi bendahara."""

    def __init__(self) -> None:
        self.cashflow_service = CashflowService()

    def _quantize(self, amount: Decimal) -> Decimal:
        return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def _next_receipt_number(self, pay_date: date) -> str:
        seq = InstallmentPayment.query.count() + 1
        code = generate_code("ANGS", seq, pay_date)
        while InstallmentPayment.query.filter_by(receipt_number=code).first():
            seq += 1
            code = generate_code("ANGS", seq, pay_date)
        return code

    def generate_schedule(
        self,
        loan_id: int,
        start_date: date | None = None,
        commit: bool = True,
    ) -> list[InstallmentSchedule]:
        loan = db.session.get(LoanApplication, loan_id)
        if not loan:
            raise ValueError("Data pinjaman tidak ditemukan.")

        existing = InstallmentSchedule.query.filter_by(loan_id=loan.id).count()
        if existing > 0:
            raise ValueError("Jadwal angsuran untuk pinjaman ini sudah pernah dibuat.")

        loan.interest_method = "flat"
        base_date = start_date or (
            loan.disbursement.disbursement_date if loan.disbursement else date.today()
        )
        principal = Decimal(str(loan.principal_amount))
        rate_percent = Decimal(str(loan.interest_rate))
        tenor = int(loan.tenor_months)

        base_principal_part = self._quantize(principal / Decimal(tenor))
        monthly_interest = self._quantize(principal * rate_percent / Decimal("100"))
        remaining_principal = principal
        schedules: list[InstallmentSchedule] = []

        for idx in range(1, tenor + 1):
            if idx == tenor:
                principal_due = self._quantize(remaining_principal)
            else:
                principal_due = base_principal_part

            interest_due = monthly_interest
            total_due = self._quantize(principal_due + interest_due)
            due_dt = add_months(base_date.replace(day=15), idx)

            schedule = InstallmentSchedule(
                loan_id=loan.id,
                installment_number=idx,
                due_date=due_dt,
                principal_due=principal_due,
                interest_due=interest_due,
                penalty_due=Decimal("0.00"),
                total_due=total_due,
                status="unpaid",
            )
            db.session.add(schedule)
            schedules.append(schedule)
            remaining_principal -= principal_due

        if commit:
            db.session.commit()
        return schedules

    def refresh_overdue_statuses(self, as_of_date: date | None = None) -> int:
        today = as_of_date or date.today()
        overdue_items = InstallmentSchedule.query.filter(
            InstallmentSchedule.status.in_(["unpaid", "partial"]),
            InstallmentSchedule.due_date < today,
        ).all()

        updated = 0
        for item in overdue_items:
            item.status = "overdue"
            # Hitung denda keterlambatan satu kali bila produk pinjaman mengatur persentase denda
            if Decimal(str(item.penalty_due or 0)) == Decimal("0.00") and item.loan and item.loan.product:
                penalty_pct = Decimal(str(item.loan.product.late_penalty_percent or 0))
                if penalty_pct > Decimal("0.00"):
                    penalty = self._quantize(
                        Decimal(str(item.principal_due)) * penalty_pct / Decimal("100")
                    )
                    item.penalty_due = penalty
                    item.total_due = self._quantize(
                        Decimal(str(item.principal_due))
                        + Decimal(str(item.interest_due))
                        + penalty
                    )
            updated += 1

        if updated:
            db.session.commit()
        return updated

    def get_paid_amount(self, schedule_id: int) -> Decimal:
        total = (
            db.session.query(func.coalesce(func.sum(InstallmentPayment.amount_paid), 0))
            .filter(
                InstallmentPayment.schedule_id == schedule_id,
                InstallmentPayment.validation_status == "approved",
            )
            .scalar()
        )
        return Decimal(str(total or 0))

    def submit_payment(
        self,
        schedule_id: int,
        payload: dict,
        proof_file=None,
    ) -> InstallmentPayment:
        schedule = (
            InstallmentSchedule.query.filter_by(id=schedule_id).with_for_update().first()
        )
        if not schedule:
            raise ValueError("Jadwal angsuran tidak ditemukan.")
        if schedule.status == "paid":
            raise ValueError("Angsuran ke-{} sudah lunas.".format(schedule.installment_number))

        pending_payment = InstallmentPayment.query.filter_by(
            schedule_id=schedule.id,
            validation_status="pending",
        ).first()
        if pending_payment:
            raise ValueError("Masih ada pembayaran angsuran ini yang menunggu validasi.")

        remaining_due = max(
            Decimal("0.00"),
            Decimal(str(schedule.total_due)) - self.get_paid_amount(schedule.id),
        )
        if remaining_due <= Decimal("0.00"):
            raise ValueError("Angsuran ini sudah lunas.")

        amount_paid = parse_decimal(payload.get("amount_paid"))
        if amount_paid <= Decimal("0.00"):
            raise ValueError("Nominal pembayaran harus lebih dari 0.")
        if amount_paid != remaining_due:
            raise ValueError(
                "Nominal pembayaran harus sama persis dengan sisa tagihan yang ditentukan."
            )

        payment_method = (payload.get("payment_method") or "cash").strip().lower()
        if payment_method not in VALID_PAYMENT_METHODS:
            raise ValueError("Metode pembayaran harus cash atau transfer.")

        if payment_method == "transfer" and not (
            proof_file and getattr(proof_file, "filename", "")
        ):
            raise ValueError("Bukti pembayaran wajib diunggah untuk metode transfer.")

        payment_date = parse_date(payload.get("payment_date"), default=date.today())

        proof_url = None
        if proof_file and getattr(proof_file, "filename", ""):
            proof_url = storage_service.save_file(proof_file, folder="payments")

        payment = InstallmentPayment(
            receipt_number=self._next_receipt_number(payment_date),
            schedule_id=schedule.id,
            payment_date=payment_date,
            amount_paid=amount_paid,
            payment_method=payment_method,
            proof_url=proof_url,
            validation_status="pending",
        )
        db.session.add(payment)
        db.session.commit()
        return payment

    def validate_payment(
        self,
        payment_id: int,
        validator_id: int,
        decision: str,
    ) -> InstallmentPayment:
        payment = db.session.get(InstallmentPayment, payment_id)
        if not payment:
            raise ValueError("Data pembayaran angsuran tidak ditemukan.")
        if payment.validation_status != "pending":
            raise ValueError("Pembayaran angsuran ini sudah divalidasi.")
        if decision not in ("approved", "rejected"):
            raise ValueError("Keputusan validasi harus 'approved' atau 'rejected'.")

        payment.validation_status = decision
        payment.validated_by = validator_id
        payment.validated_at = datetime.now(timezone.utc)

        if decision == "approved":
            db.session.flush()
            schedule = payment.schedule
            loan = schedule.loan

            approved_sum = self.get_paid_amount(schedule.id)
            if approved_sum >= Decimal(str(schedule.total_due)):
                schedule.status = "paid"
            elif approved_sum > Decimal("0.00"):
                schedule.status = "partial"

            self.cashflow_service.record_income(
                {
                    "transaction_date": payment.payment_date,
                    "category": "Pembayaran Angsuran",
                    "amount": payment.amount_paid,
                    "description": (
                        f"Angsuran ke-{schedule.installment_number} "
                        f"{loan.loan_number} - {loan.member.full_name} ({payment.receipt_number})"
                    ),
                    "reference_module": "installment",
                    "reference_id": payment.id,
                },
                recorded_by=validator_id,
                commit=False,
            )

            # Cek apakah seluruh jadwal angsuran pinjaman sudah lunas
            unpaid_count = InstallmentSchedule.query.filter(
                InstallmentSchedule.loan_id == loan.id,
                InstallmentSchedule.status != "paid",
            ).count()
            if unpaid_count == 0 and loan.status == LoanStatus.DISBURSED:
                loan.status = LoanStatus.PAID_OFF

        db.session.commit()
        return payment

    def list_schedules(
        self,
        loan_id: int | None = None,
        member_id: int | None = None,
        status: str | None = None,
    ) -> list[InstallmentSchedule]:
        self.refresh_overdue_statuses()
        query = InstallmentSchedule.query.join(LoanApplication)
        if loan_id:
            query = query.filter(InstallmentSchedule.loan_id == loan_id)
        if member_id:
            query = query.filter(LoanApplication.member_id == member_id)
        if status in ("unpaid", "partial", "paid", "overdue"):
            query = query.filter(InstallmentSchedule.status == status)
        return query.order_by(
            InstallmentSchedule.due_date.asc(),
            InstallmentSchedule.loan_id.asc(),
            InstallmentSchedule.installment_number.asc(),
        ).all()

    def list_payments(
        self,
        member_id: int | None = None,
        status: str | None = None,
    ) -> list[InstallmentPayment]:
        query = (
            InstallmentPayment.query.join(InstallmentSchedule)
            .join(LoanApplication)
        )
        if member_id:
            query = query.filter(LoanApplication.member_id == member_id)
        if status in ("pending", "approved", "rejected"):
            query = query.filter(InstallmentPayment.validation_status == status)
        return query.order_by(
            InstallmentPayment.payment_date.desc(),
            InstallmentPayment.id.desc(),
        ).all()
