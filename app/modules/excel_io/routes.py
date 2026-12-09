"""Routes Modul 9: Import data Excel (.xlsx) dan export laporan Excel (.xlsx)."""

from flask import render_template
from app.modules.excel_io import excel_io_bp


@excel_io_bp.get("/")
def index():
    # TODO: Halaman upload import Excel & tombol unduh template/export laporan
    return render_template("excel_io/index.html")


@excel_io_bp.post("/import/<string:dataset>")
def import_excel(dataset: str):
    """Dataset import yang didukung: members | savings | installments."""
    # TODO: Parsing workbook openpyxl in-memory (tanpa tulis permanen ke disk Vercel)
    return render_template("excel_io/index.html", dataset=dataset)


@excel_io_bp.get("/export/<string:report_type>")
def export_excel(report_type: str):
    """Export laporan Excel langsung sebagai BytesIO stream."""
    # TODO: Bangun file .xlsx via ExcelService & kirim via send_file(BytesIO)
    return render_template("excel_io/index.html", report_type=report_type)
