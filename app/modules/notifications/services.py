"""Service layer Modul 10: Pengiriman Email Pengingat Jatuh Tempo Angsuran."""


class NotificationService:
    """Mencari angsuran yang mendekati / melewati jatuh tempo dan mengirim email via Flask-Mail."""

    def send_due_date_reminders(self, days_before_due: int = 3) -> dict:
        # TODO: Query InstallmentSchedule (H-3, H-0, overdue) & kirim email via Flask-Mail
        return {
            "days_before_due": days_before_due,
            "processed": 0,
            "sent": 0,
            "failed": 0,
        }
