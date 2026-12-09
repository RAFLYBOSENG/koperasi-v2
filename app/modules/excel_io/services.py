"""Service layer Modul 9: Import & Export Excel menggunakan openpyxl (in-memory)."""

from io import BytesIO


class ExcelService:
    """Mengolah import/export Excel secara in-memory (ramah Vercel Serverless)."""

    def import_workbook(self, dataset: str, file_stream) -> dict:
        raise NotImplementedError

    def export_report_workbook(self, report_type: str, rows: list[dict]) -> BytesIO:
        raise NotImplementedError
