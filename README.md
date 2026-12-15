# Reservasi Konsultasi Dosen Pembimbing — Secure Containerized Application

Aplikasi web Flask + SQLite untuk mahasiswa memesan jadwal konsultasi dengan dosen pembimbing. Dikemas dengan Docker dan di-hardening (login, RBAC, secret via env, container non-root).

## Role
| Role | Hak akses |
|---|---|
| mahasiswa (user) | Ajukan booking, lihat booking miliknya sendiri |
| dosen (admin) | Lihat semua booking, setujui/tolak + catatan, hapus, buka /admin |

## Fitur
Dashboard ringkasan status • Tambah booking (validasi tanggal, jam, bentrok slot) • Setujui/Tolak/Hapus (dosen) • Login/logout • Panel /admin • Log aktivitas (halaman /admin/log, khusus dosen, juga tampil di `docker logs`)

## Tampilan (UI)
Tema **biru tua & putih**; seluruh emoji diganti ikon SVG. Termasuk: halaman login split-screen, navbar biru tua dengan avatar & menu aktif, kartu statistik, badge status (Menunggu/Disetujui/Ditolak), tabel responsif, konfirmasi sebelum hapus, tombol lihat/sembunyi password, dan halaman 403 yang rapi. CSS/JS disajikan dari folder `static/` (tanpa CDN) sehingga tetap sesuai Content-Security-Policy `default-src 'self'`.

## Cooldown Login (anti brute-force)
Jika login gagal **5 kali** berturut-turut (dosen maupun mahasiswa), akun tersebut dikunci sementara selama **60 detik**:
- Halaman login menampilkan hitung mundur dan tombol *Masuk* nonaktif.
- Selama dikunci, password yang benar pun **tidak diperiksa** (HTTP 429).
- Sebelum terkunci, pengguna melihat sisa percobaan ("Sisa percobaan: N").
- Hitungan per kombinasi IP + username (username yang tidak ada juga dihitung), disimpan di tabel `login_attempts` sehingga aman untuk banyak worker, dan di-reset setelah login berhasil.
- Kejadian `LOGIN_FAILED`, `LOGIN_LOCKED`, `LOGIN_BLOCKED` tercatat di halaman **Log Aktivitas**.
- Opsional, ubah lewat `.env`: `MAX_LOGIN_GAGAL=5` dan `LOGIN_COOLDOWN_DETIK=60` (lalu buat ulang container).

## Cara Install & Menjalankan

### Prasyarat
- **Opsi A (disarankan):** Docker Desktop (Windows/Mac) atau Docker Engine (Linux)
- **Opsi B (tanpa Docker):** Python 3.10+

### Opsi A — Dengan Docker
1. Ekstrak zip, masuk ke foldernya: `cd konsultasi-dosen`
2. Buat file environment: `copy .env.example .env` (Windows) / `cp .env.example .env` (Linux/Mac), lalu **edit `.env`**: isi `SECRET_KEY` (string acak panjang) dan ketiga password.
3. Build image: `docker build -t konsultasi-dosen .`
4. Jalankan container:
   `docker run -d --name konsultasi -p 5000:5000 --env-file .env -v konsultasi-data:/data konsultasi-dosen`
5. Buka **http://localhost:5000** dan login dengan `dosen1`, `mhs1`, atau `mhs2` (password sesuai `.env`).
6. Setelah mengubah tampilan/kode: `docker stop konsultasi && docker rm konsultasi`, lalu ulangi langkah 3–4 (data tetap aman di volume `konsultasi-data`).

### Opsi B — Tanpa Docker (Linux/Mac)
```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
export SECRET_KEY=dev DOSEN_PASSWORD=dosen123 MHS1_PASSWORD=mhs123 MHS2_PASSWORD=mhs456 DB_PATH=konsultasi.db
python app.py            # buka http://127.0.0.1:5000
```
Windows PowerShell: aktifkan venv dengan `venv\Scripts\activate`, lalu set variabel dengan `$env:SECRET_KEY="dev"` dst. (lihat bagian di bawah).

### Alur uji cepat
1. Login `mhs1` → isi form "Ajukan Konsultasi" → booking berstatus *Menunggu*.
2. Logout, login `dosen1` → klik **Setujui/Tolak** (boleh isi catatan) → status berubah.
3. Buka menu **Log Aktivitas** untuk melihat jejak login/akses ditolak.

### Troubleshooting
- `RuntimeError: SECRET_KEY, ... wajib di-set` → file `.env` belum diisi lengkap / lupa `--env-file .env`.
- Port 5000 terpakai → ganti `-p 8080:5000` lalu buka http://localhost:8080.
- Tampilan tidak berubah setelah update → build ulang image dan hard-refresh browser (Ctrl+F5).

## Menjalankan dengan Docker (Windows PowerShell)
```powershell
copy .env.example .env        # edit .env: isi SECRET_KEY dan semua password
docker build -t konsultasi-dosen .
docker run -d --name konsultasi -p 5000:5000 --env-file .env -v konsultasi-data:/data konsultasi-dosen
docker images
docker ps
```
Buka http://localhost:5000 — akun: `dosen1`, `mhs1`, `mhs2` (password sesuai `.env`).

Berhenti/hapus: `docker stop konsultasi; docker rm konsultasi`

## Bukti keamanan container
```powershell
docker exec konsultasi whoami          # appuser (bukan root)
docker exec konsultasi id              # uid=10001
docker history konsultasi-dosen        # tidak ada password di layer
docker logs konsultasi                 # log login/akses ditolak
```

## Menjalankan tes otomatis (tanpa Docker)
```powershell
python -m venv venv; venv\Scripts\activate
pip install -r requirements.txt pytest
python -m pytest tests -v
```

## Menjalankan lokal tanpa Docker (opsional)
```powershell
$env:SECRET_KEY="dev"; $env:DOSEN_PASSWORD="x"; $env:MHS1_PASSWORD="y"; $env:MHS2_PASSWORD="z"; $env:DB_PATH="konsultasi.db"
python app.py
```
