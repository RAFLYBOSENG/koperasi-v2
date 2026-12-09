"""Modul 3: Model Manajemen Anggota & Dokumen KTP."""

from app.extensions import db
from app.models.base import TimestampMixin


class Member(TimestampMixin, db.Model):
    __tablename__ = "members"

    id = db.Column(db.Integer, primary_key=True)
    member_number = db.Column(db.String(32), unique=True, nullable=False, index=True)
    nik = db.Column(db.String(32), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), nullable=True, index=True)
    phone = db.Column(db.String(32), nullable=True)
    address = db.Column(db.Text, nullable=True)
    join_date = db.Column(db.Date, nullable=False)
    ktp_photo_url = db.Column(db.String(512), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, unique=True)
    user = db.relationship("User", backref=db.backref("member_profile", uselist=False))
