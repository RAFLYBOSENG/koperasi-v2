"""Routes Modul 10: Riwayat notifikasi, trigger manual, dan endpoint Vercel Cron Job."""

from flask import current_app, jsonify, render_template, request
from app.extensions import csrf
from app.modules.notifications import notifications_bp
from app.modules.notifications.services import NotificationService


@notifications_bp.get("/")
def index():
    # TODO: Tampilkan log pengiriman email pengingat jatuh tempo
    return render_template("notifications/index.html")


@notifications_bp.get("/cron/due-reminders")
@csrf.exempt
def cron_due_reminders():
    """Endpoint yang dipanggil otomatis oleh Vercel Cron Job (`vercel.json`)."""
    expected_secret = current_app.config.get("CRON_SECRET")
    auth_header = request.headers.get("Authorization", "")
    if expected_secret and auth_header != f"Bearer {expected_secret}":
        return jsonify({"error": "Unauthorized cron request"}), 401

    result = NotificationService().send_due_date_reminders()
    return jsonify({"status": "ok", "result": result}), 200
