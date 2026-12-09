"""Service layer Modul 2: Agregasi KPI Dashboard Admin & Operasional Koperasi."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from sqlalchemy import func

from app.extensions import db
from app.models.anggota import Member
from app.models.angsuran import InstallmentPayment, InstallmentSchedule
from app.models.pinjaman import LoanApplication, LoanStatus
from app.models.simpanan import SavingsAccount, SavingsTransaction
from app.modules.angsuran.services import InstallmentService
from app.modules.kas.services import CashflowService
from app.modules.laporan.services import ReportService
from app.modules.simpanan.services import SavingsService


class DashboardService:
    """Menghitung ringkasan anggota, simpanan, pinjaman, angsuran, tunggakan, kas, dan SHU."""

    def __init__(self) -> None:
        self.savings_service = SavingsService()
        self.installment_service = InstallmentService()
        self.cashflow_service = CashflowService()
        self.report_service = ReportService()

    def get_summary_metrics(self) -> dict:
        today = date.today()
        self.installment_service.refresh_overdue_statuses(today)

        total_anggota = Member.query.count()
        anggota_aktif = Member.query.filter_by(is_active=True).count()
        anggota_nonaktif = total_anggota - anggota_aktif

        total_simpanan = Decimal(
            str(db.session.query(func.coalesce(func.sum(SavingsAccount.balance), 0)).scalar() or 0)
        )
        simpanan_per_jenis = self.savings_service.get_summary_by_type()

        active_loans_q = LoanApplication.query.filter(
            LoanApplication.status == LoanStatus.DISBURSED
        )
        jumlah_pinjaman_aktif = active_loans_q.count()
        total_pinjaman = Decimal(
            str(
                db.session.query(func.coalesce(func.sum(LoanApplication.principal_amount), 0))
                .filter(LoanApplication.status == LoanStatus.DISBURSED)
                .scalar()
                or 0
            )
        )

        total_angsuran = Decimal(
            str(
                db.session.query(func.coalesce(func.sum(InstallmentPayment.amount_paid), 0))
                .filter(InstallmentPayment.validation_status == "approved")
                .scalar()
                or 0
            )
        )

        overdue_schedules = (
            InstallmentSchedule.query.filter(InstallmentSchedule.status == "overdue")
            .order_by(InstallmentSchedule.due_date.asc())
            .all()
        )
        total_tunggakan = Decimal("0.00")
        for sch in overdue_schedules:
            paid = self.installment_service.get_paid_amount(sch.id)
            total_tunggakan += max(Decimal("0.00"), Decimal(str(sch.total_due)) - paid)

        cash_totals = self.cashflow_service.get_totals()
        shu = self.report_service.calculate_shu_report(today.year)

        pending_loans = (
            LoanApplication.query.filter(
                LoanApplication.status.in_(
                    [LoanStatus.SUBMITTED, LoanStatus.VERIFIED, LoanStatus.ANALYZED]
                )
            )
            .order_by(LoanApplication.application_date.desc(), LoanApplication.id.desc())
            .limit(5)
            .all()
        )
        ready_to_disburse = (
            LoanApplication.query.filter_by(status=LoanStatus.APPROVED)
            .order_by(LoanApplication.approved_at.desc())
            .limit(5)
            .all()
        )
        pending_savings = (
            SavingsTransaction.query.filter_by(validation_status="pending")
            .order_by(SavingsTransaction.transaction_date.desc(), SavingsTransaction.id.desc())
            .limit(5)
            .all()
        )
        pending_payments = (
            InstallmentPayment.query.filter_by(validation_status="pending")
            .order_by(InstallmentPayment.payment_date.desc(), InstallmentPayment.id.desc())
            .limit(5)
            .all()
        )

        return {
            "total_anggota": total_anggota,
            "anggota_aktif": anggota_aktif,
            "anggota_nonaktif": anggota_nonaktif,
            "total_simpanan": total_simpanan,
            "simpanan_per_jenis": simpanan_per_jenis,
            "total_pinjaman": total_pinjaman,
            "jumlah_pinjaman_aktif": jumlah_pinjaman_aktif,
            "total_angsuran": total_angsuran,
            "total_tunggakan": total_tunggakan,
            "jumlah_tunggakan": len(overdue_schedules),
            "saldo_kas": cash_totals["balance"],
            "kas_masuk": cash_totals["total_income"],
            "kas_keluar": cash_totals["total_expense"],
            "estimasi_shu": shu["net_shu"],
            "pending_loans": pending_loans,
            "ready_to_disburse": ready_to_disburse,
            "pending_savings": pending_savings,
            "pending_payments": pending_payments,
            "overdue_schedules": overdue_schedules[:5],
        }

    def get_member_summary(self, member: Member) -> dict:
        """Ringkasan dashboard pribadi khusus role Anggota."""
        today = date.today()
        self.installment_service.refresh_overdue_statuses(today)

        accounts = member.savings_accounts.all()
        total_simpanan = sum((Decimal(str(a.balance or 0)) for a in accounts), Decimal("0.00"))

        loans = member.loans.order_by(LoanApplication.id.desc()).all()
        active_loans = [l for l in loans if l.status == LoanStatus.DISBURSED]
        total_pinjaman_aktif = sum(
            (Decimal(str(l.principal_amount or 0)) for l in active_loans), Decimal("0.00")
        )

        schedules = self.installment_service.list_schedules(member_id=member.id)
        unpaid_schedules = [s for s in schedules if s.status != "paid"]
        sisa_cicilan = Decimal("0.00")
        paid_amounts: dict[int, Decimal] = {}
        for sch in unpaid_schedules:
            paid = self.installment_service.get_paid_amount(sch.id)
            paid_amounts[sch.id] = paid
            sisa_cicilan += max(Decimal("0.00"), Decimal(str(sch.total_due)) - paid)

        overdue_schedules = [s for s in schedules if s.status == "overdue"]
        total_tunggakan = sum(
            (
                max(
                    Decimal("0.00"),
                    Decimal(str(sch.total_due))
                    - paid_amounts.get(sch.id, Decimal("0.00")),
                )
                for sch in overdue_schedules
            ),
            Decimal("0.00"),
        )

        shu_member = self.report_service.calculate_member_shu(member.id, today.year)
        recent_savings = self.savings_service.list_transactions(member_id=member.id)[:5]

        return {
            "member": member,
            "accounts": accounts,
            "total_simpanan": total_simpanan,
            "loans": loans[:5],
            "jumlah_pinjaman_aktif": len(active_loans),
            "total_pinjaman_aktif": total_pinjaman_aktif,
            "unpaid_schedules": unpaid_schedules[:5],
            "jumlah_cicilan_belum_lunas": len(unpaid_schedules),
            "sisa_cicilan": sisa_cicilan,
            "jumlah_tunggakan": len(overdue_schedules),
            "total_tunggakan": total_tunggakan,
            "estimasi_shu_saya": shu_member["total_member_shu"],
            "recent_savings": recent_savings,
        }
