"""Service layer Modul 7: Pencatatan Pemasukan & Pengeluaran Kas Koperasi."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from sqlalchemy import func

from app.core.utils import generate_code, parse_date, parse_decimal
from app.extensions import db
from app.models.kas import CashTransaction


class CashflowService:
    """Mengelola mutasi kas masuk, kas keluar, dan perhitungan saldo kas koperasi."""

    def _next_voucher_number(self, flow_type: str, tx_date: date) -> str:
        prefix = "KIN" if flow_type == "income" else "KOUT"
        seq = CashTransaction.query.count() + 1
        code = generate_code(prefix, seq, tx_date)
        while CashTransaction.query.filter_by(voucher_number=code).first():
            seq += 1
            code = generate_code(prefix, seq, tx_date)
        return code

    def _record(
        self,
        flow_type: str,
        payload: dict,
        recorded_by: int,
        commit: bool = True,
    ) -> CashTransaction:
        amount = parse_decimal(payload.get("amount"))
        if amount <= Decimal("0.00"):
            raise ValueError("Nominal transaksi kas harus lebih dari 0.")

        category = (payload.get("category") or "").strip()
        if not category:
            raise ValueError("Kategori transaksi kas wajib diisi.")

        tx_date = parse_date(payload.get("transaction_date"), default=date.today())
        voucher = (payload.get("voucher_number") or "").strip() or self._next_voucher_number(
            flow_type, tx_date
        )

        entry = CashTransaction(
            voucher_number=voucher,
            transaction_date=tx_date,
            flow_type=flow_type,
            category=category,
            amount=amount,
            description=(payload.get("description") or "").strip() or None,
            reference_module=payload.get("reference_module") or "manual",
            reference_id=payload.get("reference_id"),
            recorded_by=recorded_by,
        )
        db.session.add(entry)
        if commit:
            db.session.commit()
        return entry

    def record_income(self, payload: dict, recorded_by: int, commit: bool = True) -> CashTransaction:
        return self._record("income", payload, recorded_by, commit=commit)

    def record_expense(self, payload: dict, recorded_by: int, commit: bool = True) -> CashTransaction:
        return self._record("expense", payload, recorded_by, commit=commit)

    def get_totals(
        self, start_date: date | None = None, end_date: date | None = None
    ) -> dict[str, Decimal]:
        income_q = db.session.query(func.coalesce(func.sum(CashTransaction.amount), 0)).filter(
            CashTransaction.flow_type == "income"
        )
        expense_q = db.session.query(func.coalesce(func.sum(CashTransaction.amount), 0)).filter(
            CashTransaction.flow_type == "expense"
        )
        if start_date:
            income_q = income_q.filter(CashTransaction.transaction_date >= start_date)
            expense_q = expense_q.filter(CashTransaction.transaction_date >= start_date)
        if end_date:
            income_q = income_q.filter(CashTransaction.transaction_date <= end_date)
            expense_q = expense_q.filter(CashTransaction.transaction_date <= end_date)

        total_income = Decimal(str(income_q.scalar() or 0))
        total_expense = Decimal(str(expense_q.scalar() or 0))
        return {
            "total_income": total_income,
            "total_expense": total_expense,
            "balance": total_income - total_expense,
        }

    def get_current_balance(self) -> Decimal:
        return self.get_totals()["balance"]

    def list_transactions(
        self,
        flow_type: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[CashTransaction]:
        query = CashTransaction.query
        if flow_type in ("income", "expense"):
            query = query.filter(CashTransaction.flow_type == flow_type)
        if start_date:
            query = query.filter(CashTransaction.transaction_date >= start_date)
        if end_date:
            query = query.filter(CashTransaction.transaction_date <= end_date)
        return query.order_by(CashTransaction.transaction_date.desc(), CashTransaction.id.desc()).all()
