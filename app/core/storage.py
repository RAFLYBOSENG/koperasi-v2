"""Abstraksi penyimpanan file (Foto KTP & Bukti Bayar) agar kompatibel lokal & Vercel."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any
from flask import current_app
from werkzeug.utils import secure_filename


class StorageService:
    """Menyimpan dokumen/gambar ke lokal (dev) atau cloud object storage (Vercel production)."""

    def _validate_and_build_filename(self, raw_filename: str) -> str:
        safe_name = secure_filename(raw_filename or "")
        if not safe_name or "." not in safe_name:
            raise ValueError("Nama file tidak valid atau tidak memiliki ekstensi.")

        ext = safe_name.rsplit(".", 1)[1].lower()
        allowed = current_app.config.get(
            "ALLOWED_IMAGE_EXTENSIONS", {"png", "jpg", "jpeg", "webp", "pdf"}
        )
        if ext not in allowed:
            allowed_str = ", ".join(sorted(allowed))
            raise ValueError(f"Ekstensi file '.{ext}' tidak diizinkan. Gunakan: {allowed_str}.")

        return f"{uuid.uuid4().hex[:12]}_{safe_name}"

    def save_file(self, file_obj: Any, folder: str, filename: str | None = None) -> str | None:
        """Simpan file upload (Werkzeug FileStorage atau stream) dan kembalikan URL publik."""
        if file_obj is None:
            return None

        raw_name = filename or getattr(file_obj, "filename", "")
        if not raw_name:
            return None

        unique_name = self._validate_and_build_filename(raw_name)
        backend = current_app.config.get("STORAGE_BACKEND", "local")

        if backend == "local":
            upload_root = Path(current_app.config.get("UPLOAD_FOLDER", "app/static/uploads"))
            if not upload_root.is_absolute():
                project_root = Path(current_app.root_path).parent
                upload_root = project_root / upload_root

            target_dir = upload_root / folder
            target_dir.mkdir(parents=True, exist_ok=True)
            target_path = target_dir / unique_name

            if hasattr(file_obj, "save"):
                file_obj.save(str(target_path))
            else:
                target_path.write_bytes(file_obj.read())

            return f"/static/uploads/{folder}/{unique_name}"

        raise NotImplementedError(f"Storage backend '{backend}' belum diimplementasikan.")


storage_service = StorageService()
