"""Service layer Modul 4: Master Simpanan, Setoran, Penarikan, Saldo, dan Validasi."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from sqlalchemy import func

from app.core.storage import storage_service
from app.core.utils import format_rupiah, generate_code, parse_date, parse_decimal
from app.extensions import db
from app.models.anggota import Member
from app.models.simpanan import SavingsAccount, SavingsTransaction, SavingsType
from app.modules.kas.services import CashflowService

VALID_PAYMENT_METHODS = ("cash", "transfer", "autodebit")


class SavingsMasterService:
    """Pengelolaan Master Jenis Simpanan (Pokok, Wajib, Sukarela, dll.)."""

    def list_types(self, active_only: bool = False) -> list[SavingsType]:
        query = SavingsType.query
        if active_only:
            query = query.filter(SavingsType.is_active.is_(True))
        return query.order_by(SavingsType.id.asc()).all()

    def create_type(self, payload: dict) -> SavingsType:
        code = (payload.get("code") or "").strip().lower().replace(" ", "_")
        name = (payload.get("name") or "").strip()
        description = (payload.get("description") or "").strip() or None
        default_amount = parse_decimal(payload.get("default_amount"), default=Decimal("0.00"))
        is_withdrawable = bool(payload.get("is_withdrawable", True))
        is_mandatory = bool(payload.get("is_mandatory", False))

        if not code or not name:
            raise ValueError("Kode dan nama jenis simpanan wajib diisi.")
        if default_amount < Decimal("0.00"):
            raise ValueError("Nominal default tidak boleh negatif.")
        if SavingsType.query.filter(func.lower(SavingsType.code) == code).first():
            raise ValueError(f"Kode simpanan '{code}' sudah ada.")

        item = SavingsType(
            code=code,
            name=name,
            description=description,
            default_amount=default_amount,
            is_withdrawable=is_withdrawable,
            is_mandatory=is_mandatory,
            is_active=True,
        )
        db.session.add(item)
        db.session.commit()
        return item

    def update_type(self, type_id: int, payload: dict) -> SavingsType:
        item = db.session.get(SavingsType, type_id)
        if not item:
            raise ValueError("Master jenis simpanan tidak ditemukan.")

        name = (payload.get("name") or item.name).strip()
        if not name:
            raise ValueError("Nama jenis simpanan wajib diisi.")

        default_amount = parse_decimal(payload.get("default_amount"), default=item.default_amount)
        if default_amount < Decimal("0.00"):
            raise ValueError("Nominal default tidak boleh negatif.")

        item.name = name
        item.description = (payload.get("description") or "").strip() or None
        item.default_amount = default_amount
        item.is_withdrawable = bool(payload.get("is_withdrawable", False))
        item.is_mandatory = bool(payload.get("is_mandatory", False))
        db.session.commit()
        return item

    def toggle_active(self, type_id: int) -> SavingsType:
        item = db.session.get(SavingsType, type_id)
        if not item:
            raise ValueError("Master jenis simpanan tidak ditemukan.")
        item.is_active = not item.is_active
        db.session.commit()
        return item


class SavingsService:
    """Mengelola transaksi simpanan dan validasi metode transfer/cash/autodebit."""

    def __init__(self) -> None:
        self.cashflow_service = CashflowService()

    def _next_reference_code(self, tx_type: str, tx_date: date) -> str:
        prefix = "SMP" if tx_type == "deposit" else "TRK"
        seq = SavingsTransaction.query.count() + 1
        code = generate_code(prefix, seq, tx_date)
        while SavingsTransaction.query.filter_by(reference_code=code).first():
            seq += 1
            code = generate_code(prefix, seq, tx_date)
        return code

    def get_or_create_account(self, member_id: int, savings_type_code: str) -> SavingsAccount:
        member = db.session.get(Member, member_id)
        if not member:
            raise ValueError("Anggota tidak ditemukan.")
        if not member.is_active:
            raise ValueError("Anggota berstatus nonaktif tidak dapat melakukan transaksi simpanan.")

        code = (savings_type_code or "").strip().lower()
        master = SavingsType.query.filter(func.lower(SavingsType.code) == code).first()
        if master and not master.is_active:
            raise ValueError(f"Jenis simpanan '{master.name}' sedang nonaktif.")
        if not master and code not in ("pokok", "wajib", "sukarela"):
            raise ValueError(f"Jenis simpanan '{code}' tidak terdaftar di Master Simpanan.")

        account = SavingsAccount.query.filter_by(member_id=member.id, savings_type=code).first()
        if not account:
            account = SavingsAccount(
                member_id=member.id,
                savings_type_id=master.id if master else None,
                savings_type=code,
                balance=Decimal("0.00"),
            )
            db.session.add(account)
            db.session.flush()
        elif master and not account.savings_type_id:
            account.savings_type_id = master.id
        return account

    def record_deposit(self, payload: dict, proof_file=None) -> SavingsTransaction:
        member_id = int(payload.get("member_id") or 0)
        savings_type = (payload.get("savings_type") or "").strip().lower()
        payment_method = (payload.get("payment_method") or "cash").strip().lower()
        amount = parse_decimal(payload.get("amount"))
        tx_date = parse_date(payload.get("transaction_date"), default=date.today())
        notes = (payload.get("notes") or "").strip() or None

        if amount <= Decimal("0.00"):
            raise ValueError("Nominal setoran harus lebih dari 0.")
        if payment_method not in VALID_PAYMENT_METHODS:
            raise ValueError("Metode pembayaran harus cash, transfer, atau autodebit.")

        account = self.get_or_create_account(member_id, savings_type)

        proof_url = None
        if proof_file and getattr(proof_file, "filename", ""):
            proof_url = storage_service.save_file(proof_file, folder="savings")

        tx = SavingsTransaction(
            reference_code=self._next_reference_code("deposit", tx_date),
            account_id=account.id,
            transaction_type="deposit",
            payment_method=payment_method,
            amount=amount,
            transaction_date=tx_date,
            proof_url=proof_url,
            notes=notes,
            validation_status="pending",
        )
        db.session.add(tx)
        db.session.commit()
        return tx

    def record_withdrawal(self, payload: dict) -> SavingsTransaction:
        member_id = int(payload.get("member_id") or 0)
        savings_type = (payload.get("savings_type") or "").strip().lower()
        payment_method = (payload.get("payment_method") or "cash").strip().lower()
        amount = parse_decimal(payload.get("amount"))
        tx_date = parse_date(payload.get("transaction_date"), default=date.today())
        notes = (payload.get("notes") or "").strip() or None

        if amount <= Decimal("0.00"):
            raise ValueError("Nominal penarikan harus lebih dari 0.")
        if payment_method not in VALID_PAYMENT_METHODS:
            raise ValueError("Metode pencairan penarikan harus cash, transfer, atau autodebit.")

        account = self.get_or_create_account(member_id, savings_type)
        master = account.master_type or SavingsType.query.filter_by(code=account.savings_type).first()
        if master and not master.is_withdrawable:
            raise ValueError(f"Jenis simpanan '{master.name}' tidak dapat ditarik selama keanggotaan aktif.")

        pending_withdrawals = (
            db.session.query(func.coalesce(func.sum(SavingsTransaction.amount), 0))
            .filter(
                SavingsTransaction.account_id == account.id,
                SavingsTransaction.transaction_type == "withdrawal",
                SavingsTransaction.validation_status == "pending",
            )
            .scalar()
        )
        available = Decimal(str(account.balance or 0)) - Decimal(str(pending_withdrawals or 0))
        if amount > available:
            raise ValueError(
                f"Saldo tidak mencukupi. Saldo tersedia untuk penarikan: {format_rupiah(available)}."
            )

        tx = SavingsTransaction(
            reference_code=self._next_reference_code("withdrawal", tx_date),
            account_id=account.id,
            transaction_type="withdrawal",
            payment_method=payment_method,
            amount=amount,
            transaction_date=tx_date,
            notes=notes,
            validation_status="pending",
        )
        db.session.add(tx)
        db.session.commit()
        return tx

    def validate_transaction(
        self, transaction_id: int, validator_id: int, decision: str
    ) -> SavingsTransaction:
        tx = db.session.get(SavingsTransaction, transaction_id)
        if not tx:
            raise ValueError("Transaksi simpanan tidak ditemukan.")
        if tx.validation_status != "pending":
            raise ValueError("Transaksi ini sudah divalidasi sebelumnya.")
        if decision not in ("approved", "rejected"):
            raise ValueError("Keputusan validasi harus 'approved' atau 'rejected'.")

        account = tx.account
        if decision == "approved":
            if tx.transaction_type == "deposit":
                account.balance = Decimal(str(account.balance or 0)) + Decimal(str(tx.amount))
                self.cashflow_service.record_income(
                    {
                        "transaction_date": tx.transaction_date,
                        "category": f"Setoran Simpanan ({account.savings_type.title()})",
                        "amount": tx.amount,
                        "description": f"Setoran {account.member.full_name} ({tx.reference_code})",
                        "reference_module": "savings",
                        "reference_id": tx.id,
                    },
                    recorded_by=validator_id,
                    commit=False,
                )
            elif tx.transaction_type == "withdrawal":
                current_bal = Decimal(str(account.balance or 0))
                if Decimal(str(tx.amount)) > current_bal:
                    raise ValueError("Saldo rekening simpanan tidak mencukupi untuk menyetujui penarikan.")
                account.balance = current_bal - Decimal(str(tx.amount))
                self.cashflow_service.record_expense(
                    {
                        "transaction_date": tx.transaction_date,
                        "category": f"Penarikan Simpanan ({account.savings_type.title()})",
                        "amount": tx.amount,
                        "description": f"Penarikan {account.member.full_name} ({tx.reference_code})",
                        "reference_module": "savings",
                        "reference_id": tx.id,
                    },
                    recorded_by=validator_id,
                    commit=False,
                )

        tx.validation_status = decision
        tx.validated_by = validator_id
        tx.validated_at = datetime.now(timezone.utc)
        db.session.commit()
        return tx

    def list_transactions(
        self,
        member_id: int | None = None,
        status: str | None = None,
        savings_type: str | None = None,
    ) -> list[SavingsTransaction]:
        query = SavingsTransaction.query.join(SavingsAccount)
        if member_id:
            query = query.filter(SavingsAccount.member_id == member_id)
        if status in ("pending", "approved", "rejected"):
            query = query.filter(SavingsTransaction.validation_status == status)
        if savings_type:
            query = query.filter(SavingsAccount.savings_type == savings_type.lower())
        return query.order_by(SavingsTransaction.transaction_date.desc(), SavingsTransaction.id.desc()).all()

    def get_summary_by_type(self) -> list[dict]:
        rows = (
            db.session.query(
                SavingsAccount.savings_type,
                func.count(SavingsAccount.id),
                func.coalesce(func.sum(SavingsAccount.balance), 0),
            )
            .group_by(SavingsAccount.savings_type)
            .all()
        )
        master_map = {st.code: st.name for st in SavingsType.query.all()}
        return [
            {
                "code": code,
                "name": master_map.get(code, code.title()),
                "account_count": count,
                "total_balance": Decimal(str(total or 0)),
            }
            for code, count, total in rows
        ]
