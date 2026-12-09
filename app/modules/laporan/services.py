"""Service layer Modul 8: Generasi Laporan Dasar Koperasi & Perhitungan SHU."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_DOWN
from sqlalchemy import func
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models.anggota import Member
from app.models.angsuran import InstallmentPayment, InstallmentSchedule
from app.models.kas import CashTransaction
from app.models.pinjaman import LoanApplication, LoanDisbursement, LoanStatus
from app.models.simpanan import SavingsAccount, SavingsTransaction
from app.modules.angsuran.services import InstallmentService
from app.modules.kas.services import CashflowService
from app.modules.simpanan.services import SavingsService


class ReportService:
    """Menyusun data laporan anggota, simpanan, pinjaman, angsuran, tunggakan, kas, dan SHU."""

    def __init__(self) -> None:
        self.savings_service = SavingsService()
        self.installment_service = InstallmentService()
        self.cashflow_service = CashflowService()

    def build_members_report(self, filters: dict) -> dict:
        status = filters.get("status", "all")
        query = Member.query
        if status == "active":
            query = query.filter(Member.is_active.is_(True))
        elif status == "inactive":
            query = query.filter(Member.is_active.is_(False))

        members = query.order_by(Member.join_date.desc(), Member.id.desc()).all()
        rows = []
        total_savings = Decimal("0.00")
        for m in members:
            member_savings = sum(
                (Decimal(str(acc.balance or 0)) for acc in m.savings_accounts.all()),
                Decimal("0.00"),
            )
            active_loans = m.loans.filter_by(status=LoanStatus.DISBURSED).count()
            total_savings += member_savings
            rows.append(
                {
                    "member": m,
                    "total_savings": member_savings,
                    "active_loans": active_loans,
                }
            )

        return {
            "total_members": len(members),
            "active_members": sum(1 for m in members if m.is_active),
            "inactive_members": sum(1 for m in members if not m.is_active),
            "total_savings": total_savings,
            "rows": rows,
        }

    def build_savings_report(self, filters: dict) -> dict:
        start_date = filters.get("start_date")
        end_date = filters.get("end_date")

        query = SavingsTransaction.query.filter(
            SavingsTransaction.validation_status == "approved"
        )
        if start_date:
            query = query.filter(SavingsTransaction.transaction_date >= start_date)
        if end_date:
            query = query.filter(SavingsTransaction.transaction_date <= end_date)

        transactions = query.order_by(
            SavingsTransaction.transaction_date.desc(), SavingsTransaction.id.desc()
        ).all()

        total_deposit = sum(
            (Decimal(str(t.amount)) for t in transactions if t.transaction_type == "deposit"),
            Decimal("0.00"),
        )
        total_withdrawal = sum(
            (Decimal(str(t.amount)) for t in transactions if t.transaction_type == "withdrawal"),
            Decimal("0.00"),
        )
        by_type = self.savings_service.get_summary_by_type()
        total_balance = sum((item["total_balance"] for item in by_type), Decimal("0.00"))

        return {
            "total_deposit": total_deposit,
            "total_withdrawal": total_withdrawal,
            "net_mutation": total_deposit - total_withdrawal,
            "total_balance": total_balance,
            "by_type": by_type,
            "transactions": transactions,
        }

    def build_loans_report(self, filters: dict) -> dict:
        start_date = filters.get("start_date")
        end_date = filters.get("end_date")

        query = LoanApplication.query
        if start_date:
            query = query.filter(LoanApplication.application_date >= start_date)
        if end_date:
            query = query.filter(LoanApplication.application_date <= end_date)

        loans = query.order_by(LoanApplication.application_date.desc(), LoanApplication.id.desc()).all()
        total_requested = sum((Decimal(str(l.principal_amount)) for l in loans), Decimal("0.00"))
        total_disbursed = sum(
            (
                Decimal(str(l.disbursement.disbursed_amount))
                for l in loans
                if l.disbursement is not None
            ),
            Decimal("0.00"),
        )
        active_count = sum(1 for l in loans if l.status == LoanStatus.DISBURSED)
        paid_off_count = sum(1 for l in loans if l.status == LoanStatus.PAID_OFF)

        return {
            "total_loans": len(loans),
            "active_count": active_count,
            "paid_off_count": paid_off_count,
            "total_requested": total_requested,
            "total_disbursed": total_disbursed,
            "loans": loans,
        }

    def build_installments_report(self, filters: dict) -> dict:
        start_date = filters.get("start_date")
        end_date = filters.get("end_date")

        query = InstallmentPayment.query.filter(
            InstallmentPayment.validation_status == "approved"
        )
        if start_date:
            query = query.filter(InstallmentPayment.payment_date >= start_date)
        if end_date:
            query = query.filter(InstallmentPayment.payment_date <= end_date)

        payments = query.order_by(
            InstallmentPayment.payment_date.desc(), InstallmentPayment.id.desc()
        ).all()
        total_collected = sum((Decimal(str(p.amount_paid)) for p in payments), Decimal("0.00"))

        return {
            "payment_count": len(payments),
            "total_collected": total_collected,
            "payments": payments,
        }

    def build_arrears_report(self, filters: dict) -> dict:
        today = date.today()
        self.installment_service.refresh_overdue_statuses(today)

        overdue_schedules = (
            InstallmentSchedule.query.filter(InstallmentSchedule.status == "overdue")
            .order_by(InstallmentSchedule.due_date.asc())
            .all()
        )
        rows = []
        total_arrears = Decimal("0.00")
        for sch in overdue_schedules:
            paid = self.installment_service.get_paid_amount(sch.id)
            remaining = max(Decimal("0.00"), Decimal(str(sch.total_due)) - paid)
            days_late = max(0, (today - sch.due_date).days)
            total_arrears += remaining
            rows.append(
                {
                    "schedule": sch,
                    "paid": paid,
                    "remaining": remaining,
                    "days_late": days_late,
                }
            )

        return {
            "overdue_count": len(rows),
            "total_arrears": total_arrears,
            "rows": rows,
        }

    def build_cashflow_report(self, filters: dict) -> dict:
        start_date = filters.get("start_date")
        end_date = filters.get("end_date")
        entries = self.cashflow_service.list_transactions(
            start_date=start_date, end_date=end_date
        )
        totals = self.cashflow_service.get_totals(start_date=start_date, end_date=end_date)
        return {
            "total_income": totals["total_income"],
            "total_expense": totals["total_expense"],
            "balance": totals["balance"],
            "entries": entries,
        }

    def _paid_schedules_for_year(self, fiscal_year: int) -> list[InstallmentSchedule]:
        year_start = date(fiscal_year, 1, 1)
        year_end = date(fiscal_year, 12, 31)
        return (
            InstallmentSchedule.query.join(LoanApplication)
            .join(InstallmentPayment)
            .options(joinedload(InstallmentSchedule.loan).joinedload(LoanApplication.member))
            .filter(
                InstallmentSchedule.status == "paid",
                InstallmentPayment.validation_status == "approved",
                InstallmentPayment.payment_date >= year_start,
                InstallmentPayment.payment_date <= year_end,
            )
            .distinct()
            .all()
        )

    def _allocate_pool(
        self, pool: Decimal, weights: dict[int, Decimal]
    ) -> dict[int, Decimal]:
        total_weight = sum(weights.values(), Decimal("0.00"))
        if not weights or total_weight <= Decimal("0.00"):
            return {member_id: Decimal("0.00") for member_id in weights}

        exact_shares = {
            member_id: pool * weight / total_weight for member_id, weight in weights.items()
        }
        shares = {
            member_id: share.quantize(Decimal("0.01"), rounding=ROUND_DOWN)
            for member_id, share in exact_shares.items()
        }
        remaining_cents = int((pool - sum(shares.values(), Decimal("0.00"))) * 100)
        priority = sorted(
            weights,
            key=lambda member_id: (
                -(exact_shares[member_id] - shares[member_id]),
                member_id,
            ),
        )
        for member_id in priority[:remaining_cents]:
            shares[member_id] += Decimal("0.01")
        return shares

    def calculate_shu_report(self, fiscal_year: int) -> dict:
        # Pendapatan bunga & denda dari jadwal angsuran yang lunas pada tahun buku
        paid_schedules = self._paid_schedules_for_year(fiscal_year)
        interest_income = sum(
            (Decimal(str(s.interest_due or 0)) for s in paid_schedules),
            Decimal("0.00"),
        )
        penalty_income = sum(
            (Decimal(str(s.penalty_due or 0)) for s in paid_schedules),
            Decimal("0.00"),
        )
        year_start = date(fiscal_year, 1, 1)
        year_end = date(fiscal_year, 12, 31)

        # Pendapatan biaya admin pinjaman
        admin_fee_income = Decimal(
            str(
                db.session.query(func.coalesce(func.sum(CashTransaction.amount), 0))
                .filter(
                    CashTransaction.flow_type == "income",
                    CashTransaction.category == "Biaya Admin Pinjaman",
                    CashTransaction.transaction_date >= year_start,
                    CashTransaction.transaction_date <= year_end,
                )
                .scalar()
                or 0
            )
        )

        # Pendapatan operasional lain (manual)
        other_income = Decimal(
            str(
                db.session.query(func.coalesce(func.sum(CashTransaction.amount), 0))
                .filter(
                    CashTransaction.flow_type == "income",
                    CashTransaction.reference_module == "manual",
                    CashTransaction.transaction_date >= year_start,
                    CashTransaction.transaction_date <= year_end,
                )
                .scalar()
                or 0
            )
        )

        # Beban operasional (manual expense)
        operating_expense = Decimal(
            str(
                db.session.query(func.coalesce(func.sum(CashTransaction.amount), 0))
                .filter(
                    CashTransaction.flow_type == "expense",
                    CashTransaction.reference_module == "manual",
                    CashTransaction.transaction_date >= year_start,
                    CashTransaction.transaction_date <= year_end,
                )
                .scalar()
                or 0
            )
        )

        total_revenue = interest_income + penalty_income + admin_fee_income + other_income
        net_shu = total_revenue - operating_expense
        distributable = max(Decimal("0.00"), net_shu)

        components = (
            ("cadangan", "Cadangan Umum", Decimal("15")),
            ("pasif", "SHU Seluruh Anggota / Pasif", Decimal("15")),
            ("aktif", "SHU Anggota sesuai jumlah jasa / Aktif", Decimal("53")),
            ("kesejahteraan", "Dana Kesejahteraan Karyawan", Decimal("5")),
            ("pengurus", "Dana Pengurus", Decimal("10")),
            ("risiko", "Dana Risiko", Decimal("2")),
        )
        component_amounts = self._allocate_pool(
            distributable,
            {index: percentage for index, (_, _, percentage) in enumerate(components)},
        )
        allocations = []
        for index, (key, label, percentage) in enumerate(components):
            allocations.append(
                {
                    "key": key,
                    "label": label,
                    "percentage": percentage,
                    "amount": component_amounts[index],
                }
            )

        return {
            "fiscal_year": fiscal_year,
            "interest_income": interest_income,
            "penalty_income": penalty_income,
            "admin_fee_income": admin_fee_income,
            "other_income": other_income,
            "total_revenue": total_revenue,
            "operating_expense": operating_expense,
            "net_shu": net_shu,
            "distributable_shu": distributable,
            "allocations": allocations,
        }

    def calculate_member_shu(self, member_id: int, fiscal_year: int) -> dict:
        """Menghitung alokasi SHU pasif dan aktif berdasarkan jasa tiap anggota."""
        shu_coop = self.calculate_shu_report(fiscal_year)
        components = {item["key"]: item["amount"] for item in shu_coop["allocations"]}
        eligible_members = Member.query.filter(Member.is_active.is_(True)).order_by(Member.id).all()
        eligible_ids = {member.id for member in eligible_members}
        eligible_count = len(eligible_members)

        savings_rows = (
            db.session.query(
                SavingsAccount.member_id,
                func.coalesce(func.sum(SavingsAccount.balance), 0),
            )
            .join(Member, Member.id == SavingsAccount.member_id)
            .filter(Member.is_active.is_(True))
            .group_by(SavingsAccount.member_id)
            .all()
        )
        savings_by_member = {
            member_id: Decimal(str(balance or 0)) for member_id, balance in savings_rows
        }

        interest_by_member: dict[int, Decimal] = {}
        for schedule in self._paid_schedules_for_year(fiscal_year):
            member = schedule.loan.member
            if member and member.is_active:
                interest_by_member[member.id] = interest_by_member.get(
                    member.id, Decimal("0.00")
                ) + Decimal(str(schedule.interest_due or 0))

        total_coop_savings = sum(savings_by_member.values(), Decimal("0.00"))
        total_interest_income = sum(interest_by_member.values(), Decimal("0.00"))
        service_values = {
            member_id: savings_by_member.get(member_id, Decimal("0.00"))
            + interest_by_member.get(member_id, Decimal("0.00"))
            for member_id in eligible_ids
        }
        total_service_value = sum(service_values.values(), Decimal("0.00"))

        passive_shares = self._allocate_pool(
            components["pasif"],
            {member_id: Decimal("1.00") for member_id in eligible_ids},
        )
        active_shares = self._allocate_pool(components["aktif"], service_values)
        member_savings = savings_by_member.get(member_id, Decimal("0.00"))
        member_interest_contrib = interest_by_member.get(member_id, Decimal("0.00"))
        member_service_value = service_values.get(member_id, Decimal("0.00"))
        passive_shu_member = passive_shares.get(member_id, Decimal("0.00"))
        active_shu_member = active_shares.get(member_id, Decimal("0.00"))

        return {
            "fiscal_year": fiscal_year,
            "coop_net_shu": shu_coop["net_shu"],
            "distributable_shu": shu_coop["distributable_shu"],
            "pool_passive": components["pasif"],
            "pool_active": components["aktif"],
            "eligible_member_count": eligible_count,
            "member_savings": member_savings,
            "total_coop_savings": total_coop_savings,
            "member_interest_contrib": member_interest_contrib,
            "total_interest_income": total_interest_income,
            "member_service_value": member_service_value,
            "total_service_value": total_service_value,
            "passive_shu_member": passive_shu_member,
            "active_shu_member": active_shu_member,
            "total_member_shu": passive_shu_member + active_shu_member,
        }
