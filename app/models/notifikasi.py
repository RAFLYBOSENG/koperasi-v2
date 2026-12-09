"""Modul 10: Model Log Notifikasi Email Pengingat Jatuh Tempo."""

from app.extensions import db
from app.models.base import TimestampMixin


class NotificationLog(TimestampMixin, db.Model):
    __tablename__ = "notification_logs"

    id = db.Column(db.Integer, primary_key=True)
    member_id = db.Column(db.Integer, db.ForeignKey("members.id"), nullable=False, index=True)
    schedule_id = db.Column(
        db.Integer, db.ForeignKey("installment_schedules.id"), nullable=True, index=True
    )
    recipient_email = db.Column(db.String(120), nullable=False)
    subject = db.Column(db.String(200), nullable=False)
    channel = db.Column(db.String(20), nullable=False, default="email")
    # Status: queued | sent | failed
    status = db.Column(db.String(20), nullable=False, default="queued", index=True)
    error_message = db.Column(db.Text, nullable=True)
    sent_at = db.Column(db.DateTime(timezone=True), nullable=True)
