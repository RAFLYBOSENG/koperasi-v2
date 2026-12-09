# Sistem Informasi Koperasi Simpan Pinjam

Aplikasi **Koperasi Simpan Pinjam** berbasis **Python (Flask + Jinja2)** dan **PostgreSQL (Neon)** untuk pengelolaan simpanan, pinjaman, angsuran, kas, dan perhitungan SHU dalam mata uang **Rupiah (Rp)**.

## Pembagian 3 Role Pengguna

| Role | Hak Akses Utama |
|------|-----------------|
| **Superadmin** | Akses penuh seluruh modul + Manajemen User & Role (`/auth/users`) |
| **Ketua** | Menyetujui & mencairkan pinjaman, kelola data anggota, master & validasi transaksi simpanan/angsuran, kas koperasi, laporan strategis, dan SHU |
| **Anggota** | Dashboard pribadi, data pribadi, pengajuan simpanan & pinjaman mandiri, pembayaran cicilan mandiri, serta melihat estimasi SHU pribadi |

## Struktur Direktori

```text
.
├── index.py                         # Entrypoint Flask untuk deployment Vercel
├── app/
│   ├── __init__.py                  # Flask Application Factory, filter Rupiah & registrasi Blueprint
│   ├── config.py                    # Konfigurasi aplikasi & koneksi database
│   ├── extensions.py                # SQLAlchemy, Flask-Migrate, Flask-Login, Flask-Mail, CSRF
│   ├── core/                        # Utilitas inti (RBAC 3 role, upload file, format Rupiah)
│   │   ├── decorators.py
│   │   ├── storage.py
│   │   └── utils.py
│   ├── models/                      # Model Database ORM
│   │   ├── base.py
│   │   ├── user.py
│   │   ├── anggota.py
│   │   ├── simpanan.py
│   │   ├── pinjaman.py
│   │   ├── angsuran.py
│   │   ├── kas.py
│   │   └── notifikasi.py
│   ├── modules/                     # Modul Fitur Aplikasi (routes.py & services.py)
│   │   ├── auth/                    # /auth (Login, Reset Password, Kelola User)
│   │   ├── dashboard/               # /dashboard (Dashboard Admin/Ketua & Dashboard Anggota)
│   │   ├── anggota/                 # /anggota (Data Anggota & Profil Pribadi)
│   │   ├── simpanan/                # /simpanan (Master & Transaksi Simpanan)
│   │   ├── pinjaman/                # /pinjaman (5 Skema Master Pinjaman, Pengajuan, Persetujuan, Pencairan)
│   │   ├── angsuran/                # /angsuran (Jadwal Cicilan & Pembayaran)
│   │   ├── kas/                     # /kas (Buku Kas Pemasukan & Pengeluaran)
│   │   ├── laporan/                 # /laporan (Laporan Dasar, Tunggakan, Kas, & SHU)
│   │   ├── excel_io/
│   │   └── notifications/
│   ├── templates/                   # Template HTML Jinja2 sesuai nama modul
│   └── static/uploads/              # Penyimpanan unggahan lokal untuk pengembangan
├── public/static/                   # CSS dan JavaScript yang disajikan melalui CDN Vercel
├── migrations/                      # Migrasi database (Flask-Migrate / Alembic)
├── scripts/
│   └── seed.py                      # Seeder akun awal, master simpanan, & 5 skema produk pinjaman
├── tests/
│   └── test_app.py                  # Pengujian otomatis seluruh alur aplikasi
└── run.py                           # Menjalankan server lokal
```

## Cara Menjalankan di Lokal

1. Aktifkan *virtual environment* dan pasang dependensi:
   ```powershell
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. Isi konfigurasi database pada file `.env`, lalu jalankan *seeder* data awal:
   ```powershell
   python scripts/seed.py
   ```
3. Jalankan aplikasi:
   ```powershell
   python run.py
   ```
   Buka `http://127.0.0.1:5000` di browser.
