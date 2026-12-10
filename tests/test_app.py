"""Pengujian menyeluruh aplikasi Koperasi Simpan Pinjam (3 Role, Format Rupiah, & Modul Indonesia)."""

from __future__ import annotations

import io
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import pytest

from app import create_app
from app.core.utils import add_months, format_rupiah, parse_decimal
from app.extensions import db
from app.models.anggota import Member
from app.models.angsuran import InstallmentPayment, InstallmentSchedule
from app.models.kas import CashTransaction
from app.models.pinjaman import LoanApplication, LoanProduct, LoanStatus
from app.models.simpanan import SavingsAccount, SavingsTransaction, SavingsType
from app.models.user import User, UserRole
from app.modules.laporan.services import ReportService
from scripts.seed import seed_default_users, seed_master_defaults


@pytest.fixture()
def app(tmp_path):
    flask_app = create_app("testing")
    flask_app.config["UPLOAD_FOLDER"] = str(tmp_path / "uploads")
    with flask_app.app_context():
        db.create_all()
        seed_default_users()
        seed_master_defaults()
        yield flask_app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def login_as(client, username: str, password: str):
    return client.post(
        "/auth/login",
        data={"username": username, "password": password},
        follow_redirects=True,
    )


def test_app_factory_blueprints_and_rupiah_parser(app):
    expected_blueprints = {
        "auth",
        "dashboard",
        "anggota",
        "simpanan",
        "pinjaman",
        "angsuran",
        "kas",
        "laporan",
        "excel_io",
        "notifications",
    }
    assert expected_blueprints.issubset(set(app.blueprints.keys()))

    # Verifikasi parsing dan format Rupiah Indonesia
    assert parse_decimal("Rp 1.500.000") == Decimal("1500000")
    assert parse_decimal("500.000") == Decimal("500000")
    assert parse_decimal("50.000") == Decimal("50000")
    assert parse_decimal("1,5") == Decimal("1.5")
    assert format_rupiah(Decimal("3000000")) == "Rp 3.000.000"


def test_health_endpoint(client):
    root_response = client.get("/")
    assert root_response.status_code == 302
    assert root_response.headers["Location"].endswith("/dashboard/")

    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


def test_static_assets_and_uploaded_files_are_served(client, app):
    assert client.get("/static/css/main.css").status_code == 200
    assert client.get("/static/js/main.js").status_code == 200

    upload_dir = Path(app.config["UPLOAD_FOLDER"]) / "proofs"
    upload_dir.mkdir(parents=True)
    (upload_dir / "sample.txt").write_text("upload", encoding="utf-8")
    response = client.get("/static/uploads/proofs/sample.txt")
    assert response.status_code == 200
    assert response.data == b"upload"


def test_shu_allocation_and_member_shares_use_new_composition(app):
    with app.app_context():
        admin = User.query.filter_by(username="admin").first()
        db.session.add(
            CashTransaction(
                voucher_number="SHU-TEST-001",
                transaction_date=date(2025, 6, 1),
                flow_type="income",
                category="Pendapatan Lain",
                amount=Decimal("10000.00"),
                reference_module="manual",
                recorded_by=admin.id,
            )
        )
        members = [
            Member(
                member_number=f"SHU-{index}",
                nik=f"SHU-NIK-{index}",
                full_name=f"Anggota SHU {index}",
                join_date=date(2025, 1, 1),
                is_active=index != 3,
            )
            for index in range(1, 4)
        ]
        db.session.add_all(members)
        db.session.flush()
        db.session.add_all(
            [
                SavingsAccount(
                    member_id=members[0].id, savings_type="pokok", balance=Decimal("1000.00")
                ),
                SavingsAccount(
                    member_id=members[1].id, savings_type="pokok", balance=Decimal("3000.00")
                ),
                SavingsAccount(
                    member_id=members[2].id, savings_type="pokok", balance=Decimal("9999.00")
                ),
            ]
        )
        db.session.commit()

        service = ReportService()
        report = service.calculate_shu_report(2025)
        assert [item["percentage"] for item in report["allocations"]] == [
            Decimal("15"),
            Decimal("15"),
            Decimal("53"),
            Decimal("5"),
            Decimal("10"),
            Decimal("2"),
        ]
        assert sum((item["amount"] for item in report["allocations"]), Decimal("0.00")) == Decimal(
            "10000.00"
        )
        tiny_allocations = service._allocate_pool(
            Decimal("0.03"),
            {index: percentage for index, percentage in enumerate((15, 15, 53, 5, 10, 2))},
        )
        assert sum(tiny_allocations.values(), Decimal("0.00")) == Decimal("0.03")
        assert all(amount >= Decimal("0.00") for amount in tiny_allocations.values())

        member_shu = service.calculate_member_shu(members[0].id, 2025)
        assert member_shu["eligible_member_count"] == 2
        assert member_shu["passive_shu_member"] == Decimal("750.00")
        assert member_shu["member_service_value"] == Decimal("1000.00")
        assert member_shu["active_shu_member"] == Decimal("1325.00")
        assert member_shu["total_member_shu"] == Decimal("2075.00")


def test_login_rbac_user_management_and_reset_password(app, client):
    res = client.get("/dashboard/")
    assert res.status_code == 302
    assert "/auth/login" in res.headers["Location"]

    res = login_as(client, "admin", "salah123")
    assert b"tidak sesuai" in res.data

    # Login sebagai ketua -> tidak boleh akses manajemen user (403), boleh akses laporan & kas
    res = login_as(client, "ketua", "Ketua@123")
    assert res.status_code == 200
    assert client.get("/auth/users").status_code == 403
    assert client.get("/laporan/").status_code == 200
    assert client.get("/kas/").status_code == 200

    # Login sebagai superadmin
    client.post("/auth/logout", follow_redirects=True)
    res = login_as(client, "admin", "Admin@123")
    assert b"Dashboard Koperasi" in res.data

    # Tambah user anggota baru melalui manajemen user -> otomatis terhubung profil Member
    res = client.post(
        "/auth/users",
        data={
            "form_action": "create",
            "username": "anggota_baru",
            "full_name": "Anggota Baru",
            "email": "anggotabaru@koperasi.com",
            "role": UserRole.ANGGOTA,
            "password": "password123",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    with app.app_context():
        new_u = User.query.filter_by(username="anggota_baru").first()
        assert new_u is not None
        assert new_u.role == UserRole.ANGGOTA
        assert new_u.member_profile is not None
        new_u_id = new_u.id

    client.post(f"/auth/users/{new_u_id}/toggle-status", follow_redirects=True)
    with app.app_context():
        assert db.session.get(User, new_u_id).is_active is False

    # Reset password flow untuk ketua
    client.post("/auth/logout", follow_redirects=True)
    res = client.post(
        "/auth/reset-password",
        data={"action": "request", "email": "ketua@koperasi.com"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    with app.app_context():
        from app.models.user import PasswordResetToken

        token_obj = PasswordResetToken.query.order_by(PasswordResetToken.id.desc()).first()
        assert token_obj is not None
        token_val = token_obj.token

    res = client.post(
        "/auth/reset-password",
        data={
            "action": "confirm",
            "token": token_val,
            "new_password": "newpassword123",
            "confirm_password": "newpassword123",
        },
        follow_redirects=True,
    )
    assert b"Password berhasil diperbarui" in res.data
    res = login_as(client, "ketua", "newpassword123")
    assert b"Dashboard Koperasi" in res.data


def test_full_cooperative_business_workflow_with_rupiah_inputs(app, client):
    login_as(client, "admin", "Admin@123")

    # 1. Data Anggota + Upload KTP + Akun Anggota
    res = client.post(
        "/anggota/tambah",
        data={
            "nik": "3201010101010001",
            "full_name": "Budi Santoso",
            "email": "budi@example.com",
            "phone": "081234567890",
            "address": "Jl. Merdeka No. 10",
            "join_date": date.today().isoformat(),
            "create_user_account": "on",
            "account_username": "budi",
            "account_password": "password123",
            "ktp_photo": (io.BytesIO(b"fake-image-bytes"), "ktp_budi.jpg"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Budi Santoso" in res.data

    with app.app_context():
        member = Member.query.filter_by(nik="3201010101010001").first()
        assert member is not None
        assert member.ktp_photo_url is not None
        assert member.savings_accounts.count() == 3
        member_id = member.id

    # 2. Master Simpanan + Transaksi Setoran & Penarikan dengan format Rupiah bertitik ribuan
    res = client.post(
        "/simpanan/master",
        data={
            "form_action": "create",
            "code": "pendidikan",
            "name": "Simpanan Pendidikan",
            "default_amount": "100.000",
            "is_withdrawable": "on",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    with app.app_context():
        st_pend = SavingsType.query.filter_by(code="pendidikan").first()
        assert st_pend is not None
        assert st_pend.default_amount == Decimal("100000.00")

    client.post(
        "/simpanan/setor",
        data={
            "member_id": str(member_id),
            "savings_type": "sukarela",
            "payment_method": "transfer",
            "amount": "1.000.000",
            "transaction_date": date.today().isoformat(),
            "notes": "Setoran awal",
        },
        follow_redirects=True,
    )
    with app.app_context():
        deposit_tx = SavingsTransaction.query.filter_by(transaction_type="deposit").first()
        assert deposit_tx is not None
        deposit_id = deposit_tx.id

    client.post(
        f"/simpanan/{deposit_id}/validasi",
        data={"decision": "approved"},
        follow_redirects=True,
    )
    with app.app_context():
        acc = SavingsAccount.query.filter_by(member_id=member_id, savings_type="sukarela").first()
        assert acc.balance == Decimal("1000000.00")
        assert CashTransaction.query.filter_by(reference_module="savings", flow_type="income").count() == 1

    client.post(
        "/simpanan/tarik",
        data={
            "member_id": str(member_id),
            "savings_type": "sukarela",
            "payment_method": "cash",
            "amount": "200.000",
            "transaction_date": date.today().isoformat(),
            "auto_validate": "on",
        },
        follow_redirects=True,
    )
    with app.app_context():
        acc = SavingsAccount.query.filter_by(member_id=member_id, savings_type="sukarela").first()
        assert acc.balance == Decimal("800000.00")

    # 3. Master Pinjaman + Pengajuan -> Persetujuan -> Pencairan (input Rupiah bertitik ribuan)
    client.post(
        "/pinjaman/master",
        data={
            "form_action": "create",
            "code": "MIKRO",
            "name": "Pinjaman Mikro",
            "interest_rate": "2.00",
            "interest_method": "flat",
            "min_amount": "500.000",
            "max_amount": "10.000.000",
            "min_tenor": "2",
            "max_tenor": "12",
            "admin_fee_percent": "1.00",
            "late_penalty_percent": "0.50",
        },
        follow_redirects=True,
    )
    with app.app_context():
        prod = LoanProduct.query.filter_by(code="MIKRO").first()
        assert prod is not None
        prod_id = prod.id

    client.post(
        "/pinjaman/ajukan",
        data={
            "member_id": str(member_id),
            "loan_product_id": str(prod_id),
            "principal_amount": "3.000.000",
            "tenor_months": "3",
            "interest_rate": "2.00",
            "application_date": date.today().isoformat(),
            "purpose": "Modal dagang",
        },
        follow_redirects=True,
    )
    with app.app_context():
        loan = LoanApplication.query.first()
        assert loan is not None
        assert loan.status == LoanStatus.SUBMITTED
        assert loan.admin_fee == Decimal("30000.00")
        loan_id = loan.id

    client.post(
        f"/pinjaman/{loan_id}/persetujuan",
        data={"decision": "approve", "decision_notes": "Disetujui penuh"},
        follow_redirects=True,
    )
    client.post(
        f"/pinjaman/{loan_id}/cairkan",
        data={
            "disbursement_date": date.today().isoformat(),
            "disbursement_method": "transfer",
            "disbursed_amount": "3.000.000",
            "reference_number": "TRF-001",
        },
        follow_redirects=True,
    )

    with app.app_context():
        loan = db.session.get(LoanApplication, loan_id)
        assert loan.status == LoanStatus.DISBURSED
        schedules = InstallmentSchedule.query.filter_by(loan_id=loan_id).order_by(
            InstallmentSchedule.installment_number.asc()
        ).all()
        assert len(schedules) == 3
        assert sum(s.principal_due for s in schedules) == Decimal("3000000.00")
        assert schedules[0].interest_due == Decimal("60000.00")
        assert schedules[0].total_due == Decimal("1060000.00")
        assert [s.due_date for s in schedules] == [
            add_months(date.today().replace(day=15), idx) for idx in range(1, 4)
        ]
        assert sum(s.interest_due for s in schedules) == Decimal("180000.00")
        assert sum(s.total_due for s in schedules) == Decimal("3180000.00")
        schedule_ids = [s.id for s in schedules]

    missing_proof = client.post(
        f"/angsuran/{schedule_ids[0]}/bayar",
        data={
            "payment_date": date.today().isoformat(),
            "amount_paid": "1.060.000",
            "payment_method": "transfer",
        },
        follow_redirects=True,
    )
    assert b"Bukti pembayaran wajib diunggah" in missing_proof.data

    invalid_method = client.post(
        f"/angsuran/{schedule_ids[0]}/bayar",
        data={
            "payment_date": date.today().isoformat(),
            "amount_paid": "1.060.000",
            "payment_method": "autodebit",
        },
        follow_redirects=True,
    )
    assert b"Metode pembayaran harus cash atau transfer" in invalid_method.data

    cash_payment = client.post(
        f"/angsuran/{schedule_ids[0]}/bayar",
        data={
            "payment_date": date.today().isoformat(),
            "amount_paid": "1.060.000",
            "payment_method": "cash",
            "auto_validate": "on",
        },
        follow_redirects=True,
    )
    assert b"berhasil dicatat dan langsung divalidasi" in cash_payment.data

    # 4. Pembayaran & Validasi seluruh jadwal angsuran -> status pinjaman otomatis LUNAS
    for idx, sch_id in enumerate(schedule_ids[1:], start=1):
        client.post(
            f"/angsuran/{sch_id}/bayar",
            data={
                "payment_date": date.today().isoformat(),
                "amount_paid": "1.060.000",
                "payment_method": "transfer",
                "proof_file": (io.BytesIO(b"proof"), f"bukti_{idx}.png"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )

    with app.app_context():
        payments = InstallmentPayment.query.all()
        assert len(payments) == 3
        payment_ids = [p.id for p in payments if p.validation_status == "pending"]

    for pid in payment_ids:
        client.post(
            f"/angsuran/pembayaran/{pid}/validasi",
            data={"decision": "approved"},
            follow_redirects=True,
        )

    with app.app_context():
        loan = db.session.get(LoanApplication, loan_id)
        assert loan.status == LoanStatus.PAID_OFF
        assert all(s.status == "paid" for s in loan.installment_schedules.all())

    # 5. Laporan Dasar berbahasa Indonesia & Dashboard
    for jenis in ("anggota", "simpanan", "pinjaman", "angsuran", "tunggakan", "kas", "shu"):
        res = client.get(f"/laporan/{jenis}")
        assert res.status_code == 200
        assert b"Rp " in res.data

    res = client.get("/dashboard/")
    assert res.status_code == 200
    assert b"Dashboard Koperasi" in res.data


def test_overdue_detection_and_arrears_report(app, client):
    login_as(client, "admin", "Admin@123")
    with app.app_context():
        from app.modules.anggota.services import MemberService
        from app.modules.pinjaman.services import LoanService

        member = MemberService().create_member(
            {"nik": "3201010101019999", "full_name": "Siti Aminah", "join_date": "2026-01-01"}
        )
        prod = LoanProduct.query.filter_by(code="SOLUSI_CEPAT").first()
        loan_svc = LoanService()
        admin = User.query.filter_by(username="admin").first()
        loan = loan_svc.submit_application(
            {
                "member_id": member.id,
                "loan_product_id": prod.id,
                "principal_amount": "1.000.000",
                "tenor_months": 2,
                "application_date": "2026-01-01",
            }
        )
        loan_svc.approve_or_reject(loan.id, admin.id, approved=True)
        past_date = date.today() - timedelta(days=45)
        loan_svc.disburse(
            loan.id,
            admin.id,
            {
                "disbursement_date": past_date.isoformat(),
                "disbursement_method": "cash",
                "disbursed_amount": "1.000.000",
            },
        )
        member_id = member.id

    res = client.get("/laporan/tunggakan")
    assert res.status_code == 200
    assert b"Siti Aminah" in res.data
    with app.app_context():
        overdue_items = InstallmentSchedule.query.filter_by(status="overdue").all()
        assert len(overdue_items) >= 1
        assert overdue_items[0].penalty_due > Decimal("0.00")

        from app.modules.dashboard.services import DashboardService

        member = db.session.get(Member, member_id)
        member_summary = DashboardService().get_member_summary(member)
        assert member_summary["jumlah_tunggakan"] >= 1
        assert member_summary["total_tunggakan"] > Decimal("0.00")


def test_member_login_repairs_existing_member_link(app, client):
    with app.app_context():
        member = Member(
            member_number="ANG-202612-0099",
            nik="3201010101010099",
            full_name="Anggota Lama",
            email="anggota.lama@example.com",
            join_date=date.today(),
            is_active=True,
        )
        user = User(
            username="anggota_lama",
            email="anggota.lama@example.com",
            full_name="Anggota Lama",
            role=UserRole.ANGGOTA,
            is_active=True,
        )
        user.set_password("password123")
        db.session.add_all([member, user])
        db.session.commit()
        member_id = member.id
        user_id = user.id

    response = login_as(client, "anggota_lama", "password123")
    assert response.status_code == 200
    assert b"Halo, Anggota Lama" in response.data

    with app.app_context():
        linked_member = db.session.get(Member, member_id)
        assert linked_member is not None
        assert linked_member.user_id == user_id


def test_validation_guards_and_member_role_isolation(app, client):
    login_as(client, "admin", "Admin@123")

    client.post(
        "/anggota/tambah",
        data={
            "nik": "3201010101018888",
            "full_name": "Andi Wijaya",
            "email": "andi@example.com",
            "join_date": date.today().isoformat(),
            "account_username": "andi_member",
            "account_password": "password123",
        },
        follow_redirects=True,
    )
    with app.app_context():
        member = Member.query.filter_by(nik="3201010101018888").first()
        assert member.user is not None
        member_id = member.id
        member_no = member.member_number

    assert client.get(f"/anggota/{member_id}").status_code == 200
    assert client.get(f"/anggota/{member_id}/ubah").status_code == 200
    assert client.get("/simpanan/master").status_code == 200
    assert client.get("/pinjaman/master").status_code == 200
    assert client.get("/kas/").status_code == 200

    client.post(
        "/simpanan/setor",
        data={
            "member_id": str(member_id),
            "savings_type": "pokok",
            "payment_method": "cash",
            "amount": "100.000",
            "transaction_date": date.today().isoformat(),
            "auto_validate": "on",
        },
        follow_redirects=True,
    )
    res = client.post(
        "/simpanan/tarik",
        data={
            "member_id": str(member_id),
            "savings_type": "pokok",
            "payment_method": "cash",
            "amount": "50.000",
            "transaction_date": date.today().isoformat(),
        },
        follow_redirects=True,
    )
    assert b"tidak dapat ditarik" in res.data

    # Uji login ANGGOTA & layanan mandiri
    client.post("/auth/logout", follow_redirects=True)
    res = login_as(client, member_no, "password123")
    assert res.status_code == 200
    assert b"Halo, Andi Wijaya" in res.data
    assert b"Estimasi SHU Saya" not in res.data

    assert client.get("/anggota/").status_code == 403
    assert client.get("/laporan/").status_code == 403
    assert client.get("/kas/").status_code == 403
    assert client.get("/auth/users").status_code == 403
    assert client.get("/anggota/profil").status_code == 200
    assert client.get("/simpanan/").status_code == 200
    savings_home = client.get("/simpanan/")
    assert b"Riwayat Transaksi Simpanan" not in savings_home.data
    assert client.get("/simpanan/riwayat").status_code == 200
    assert b"Riwayat Transaksi Simpanan" in client.get("/simpanan/riwayat").data
    assert client.get("/simpanan/rekening").status_code == 200
    assert client.get("/pinjaman/").status_code == 200
    assert b"Daftar Skema Produk Pinjaman" not in client.get("/pinjaman/").data
    assert b"Skema Produk Pinjaman" in client.get("/pinjaman/produk").data
    assert client.get("/angsuran/").status_code == 200
    assert b"Riwayat Pembayaran Cicilan" in client.get("/angsuran/riwayat").data
    assert client.get("/laporan/shu-saya").status_code == 403

    res_dep = client.post(
        "/simpanan/setor",
        data={
            "savings_type": "sukarela",
            "payment_method": "transfer",
            "amount": "250.000",
            "transaction_date": date.today().isoformat(),
            "auto_validate": "on",
        },
        follow_redirects=True,
    )
    assert res_dep.status_code == 200
    with app.app_context():
        pending_tx = SavingsTransaction.query.filter_by(
            validation_status="pending", amount=Decimal("250000.00")
        ).first()
        assert pending_tx is not None
        tx_id = pending_tx.id

    client.post("/auth/logout", follow_redirects=True)
    login_as(client, "ketua", "Ketua@123")
    client.post(f"/simpanan/{tx_id}/validasi", data={"decision": "approved"}, follow_redirects=True)
    with app.app_context():
        assert db.session.get(SavingsTransaction, tx_id).validation_status == "approved"


def test_five_standard_loan_products_and_flat_calculations(app, client):
    login_as(client, "admin", "Admin@123")

    with app.app_context():
        from app.modules.anggota.services import MemberService
        from app.modules.pinjaman.services import LoanService

        products = LoanProduct.query.filter_by(is_active=True).order_by(LoanProduct.id.asc()).all()
        assert len(products) == 5

        expected = [
            ("JANGKA_PENDEK", "Pinjaman Jangka Pendek", 1, 12, Decimal("1.50"), "flat"),
            ("JANGKA_PANJANG_24", "Pinjaman Jangka Panjang", 13, 24, Decimal("0.80"), "flat"),
            ("JANGKA_PANJANG_120", "Pinjaman Jangka Panjang", 25, 120, Decimal("0.75"), "flat"),
            ("SOLUSI_CEPAT", "Solusi Cepat", 1, 2, Decimal("2.00"), "flat"),
            ("MODAL_BISNIS", "Modal Bisnis", 1, 120, Decimal("0.50"), "flat"),
        ]
        for prod, (code, name, min_t, max_t, rate, method) in zip(products, expected):
            assert prod.code == code
            assert prod.name == name
            assert prod.min_tenor == min_t
            assert prod.max_tenor == max_t
            assert prod.interest_rate == rate
            assert prod.interest_method == method

        member = MemberService().create_member(
            {"nik": "3201010101017777", "full_name": "Dewi Lestari", "join_date": "2026-01-01"}
        )
        admin = User.query.filter_by(username="admin").first()
        loan_svc = LoanService()

        jp24 = LoanProduct.query.filter_by(code="JANGKA_PANJANG_24").first()
        loan_jp = loan_svc.submit_application(
            {
                "member_id": member.id,
                "loan_product_id": jp24.id,
                "principal_amount": "Rp 12.000.000",
                "tenor_months": 36,
                "interest_rate": "9.99",
            }
        )
        assert loan_jp.product.code == "JANGKA_PANJANG_120"
        assert loan_jp.interest_rate == Decimal("0.75")
        assert loan_jp.interest_method == "flat"

        sc = LoanProduct.query.filter_by(code="SOLUSI_CEPAT").first()
        with pytest.raises(ValueError, match="1 s/d 2 bulan"):
            loan_svc.submit_application(
                {
                    "member_id": member.id,
                    "loan_product_id": sc.id,
                    "principal_amount": "Rp 1.000.000",
                    "tenor_months": 3,
                }
            )

        mb = LoanProduct.query.filter_by(code="MODAL_BISNIS").first()
        loan_mb = loan_svc.submit_application(
            {
                "member_id": member.id,
                "loan_product_id": mb.id,
                "principal_amount": "Rp 12.000.000",
                "tenor_months": 120,
            }
        )
        assert loan_mb.interest_rate == Decimal("0.50")
        loan_svc.approve_or_reject(loan_mb.id, admin.id, approved=True)
        loan_svc.disburse(
            loan_mb.id,
            admin.id,
            {
                "disbursement_date": "2026-02-01",
                "disbursement_method": "transfer",
                "disbursed_amount": "12.000.000",
            },
        )
        schedules = InstallmentSchedule.query.filter_by(loan_id=loan_mb.id).all()
        assert len(schedules) == 120
        assert sum(s.principal_due for s in schedules) == Decimal("12000000.00")
        assert schedules[0].principal_due == Decimal("100000.00")
        assert schedules[0].interest_due == Decimal("60000.00")
        assert schedules[0].total_due == Decimal("160000.00")
