"""Helper umum untuk format mata uang, tanggal, parsing angka, dan kode transaksi."""

from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def format_rupiah(amount: Decimal | float | int | None) -> str:
    """Format angka ke tampilan Rupiah Indonesia (contoh: Rp 1.500.000)."""
    if amount is None:
        return "Rp 0"
    value = Decimal(str(amount)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    sign = "-" if value < 0 else ""
    formatted = f"{abs(int(value)):,}".replace(",", ".")
    return f"{sign}Rp {formatted}"


def format_angka_id(amount: Decimal | float | int | None) -> str:
    """Format angka nominal dengan titik ribuan tanpa 'Rp' untuk nilai input (contoh: 1.500.000)."""
    if amount is None:
        return "0"
    value = Decimal(str(amount)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    sign = "-" if value < 0 else ""
    return f"{sign}{abs(int(value)):,}".replace(",", ".")


def format_date(value: date | datetime | None) -> str:
    """Format tanggal ke DD/MM/YYYY."""
    if value is None:
        return "-"
    return value.strftime("%d/%m/%Y")


def parse_decimal(raw_value: str | int | float | Decimal | None, default: Decimal | None = None) -> Decimal:
    """Konversi input string angka/Rupiah (contoh: 'Rp 1.500.000', '500.000', '1,5') menjadi Decimal."""
    if raw_value is None or str(raw_value).strip() == "":
        if default is not None:
            return default
        raise ValueError("Nilai nominal tidak boleh kosong.")
    if isinstance(raw_value, Decimal):
        return raw_value
    if isinstance(raw_value, (int, float)):
        return Decimal(str(raw_value))

    cleaned = str(raw_value).strip()
    cleaned = re.sub(r"^[Rr][Pp]\.?\s*", "", cleaned).replace(" ", "")

    if "," in cleaned and "." in cleaned:
        # Format Indonesia lengkap: 1.500.000,50
        cleaned = cleaned.replace(".", "").replace(",", ".")
    elif re.match(r"^-?\d{1,3}(\.\d{3})+$", cleaned):
        # Format titik ribuan Rupiah tanpa desimal: 50.000 / 500.000 / 1.500.000
        cleaned = cleaned.replace(".", "")
    elif "," in cleaned:
        # Format koma desimal Indonesia: 1,5 atau 0,75
        cleaned = cleaned.replace(",", ".")

    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Format nominal tidak valid: '{raw_value}'.") from exc


def parse_date(raw_value: str | date | None, default: date | None = None) -> date:
    """Konversi string YYYY-MM-DD menjadi objek date."""
    if raw_value is None or str(raw_value).strip() == "":
        if default is not None:
            return default
        return datetime.now(timezone.utc).date()
    if isinstance(raw_value, date) and not isinstance(raw_value, datetime):
        return raw_value
    try:
        return datetime.strptime(str(raw_value).strip(), "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"Format tanggal harus YYYY-MM-DD, diterima: '{raw_value}'.") from exc


def add_months(source_date: date, months: int) -> date:
    """Menambahkan sejumlah bulan ke suatu tanggal dengan penanganan akhir bulan yang aman."""
    month_index = source_date.month - 1 + months
    year = source_date.year + month_index // 12
    month = month_index % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    day = min(source_date.day, last_day)
    return date(year, month, day)


def generate_code(prefix: str, sequence: int, ref_date: date | None = None) -> str:
    """Membuat kode unik transaksi/anggota (contoh: ANG-202612-0001)."""
    dt = ref_date or datetime.now(timezone.utc).date()
    return f"{prefix.upper()}-{dt.strftime('%Y%m')}-{sequence:04d}"
