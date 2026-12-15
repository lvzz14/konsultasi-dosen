# DRAFT LAPORAN — Reservasi Konsultasi Dosen Pembimbing
> Ganti [NAMA], [NIM]. Tempel screenshot di bagian bertanda 📷. Target 10–15 halaman.
> Disarankan juga menunjukkan kondisi "SEBELUM" (versi awal tanpa login/role) agar terlihat bukti aplikasi menjadi lebih aman.

## BAB 1 — Pendahuluan
**Latar belakang.** Penjadwalan konsultasi dengan dosen pembimbing sering dilakukan lewat chat sehingga jadwal bentrok dan tidak tercatat. Aplikasi web sederhana dapat merapikannya, tetapi data konsultasi harus dilindungi: mahasiswa tidak boleh melihat data mahasiswa lain, dan hanya dosen yang boleh menyetujui jadwal.
**Tujuan.** Membuat aplikasi, mengemasnya dengan Docker, menilai risiko, menerapkan authentication, RBAC, least privilege, secret management, container security, dan membuktikannya lewat pengujian.
**Deskripsi.** Mahasiswa mengajukan booking (topik, tanggal, jam); dosen menyetujui/menolak dengan catatan.

## BAB 2 — Perancangan Aplikasi
- **Arsitektur:** Browser → Container Docker (Gunicorn + Flask) → SQLite di volume `/data`.
- **Fitur:** dashboard, ajukan booking, lihat booking, setujui/tolak, hapus, login/logout, panel admin.
- **Database:** `users(id, username, password_hash, role)`; `bookings(id, mahasiswa, topik, tanggal, jam, status, catatan_dosen)`.
- **Flow:** Login → Authentication → Authorization (role) → Dashboard/aksi → Database.
📷 Diagram flow, screenshot source code

## BAB 3 — Containerization
Alur: Source Code → Dockerfile → Docker Image → Docker Container → Web Application.
| Instruksi | Fungsi |
|---|---|
| FROM python:3.12-slim | Base image minimal |
| WORKDIR /app | Direktori kerja |
| COPY requirements.txt + RUN pip install | Pasang dependency (layer cache) |
| COPY app.py, templates | Salin aplikasi |
| RUN useradd … ; USER appuser | Buat & pakai user non-root |
| EXPOSE 5000 | Port aplikasi |
| CMD gunicorn | Perintah start (debug mati) |
Perintah: `docker build -t konsultasi-dosen .` lalu `docker run -d --name konsultasi -p 5000:5000 --env-file .env -v konsultasi-data:/data konsultasi-dosen`
📷 docker build, docker images, docker ps, aplikasi di browser

## BAB 4 — Security Assessment
Temuan pada versi awal (sebelum hardening) dan kontrol perbaikannya:
| No | Asset | Threat | Vulnerability | Risk | Security Control | Status |
|---|---|---|---|---|---|---|
| 1 | Akun pengguna | Akses tanpa identitas / credential theft | Tidak ada authentication | High | Login + password hash | Fixed |
| 2 | Data booking | Mahasiswa melihat/mengubah data orang lain | Semua user akses sama (excessive privilege) | High | RBAC dosen/mahasiswa + filter data per user | Fixed |
| 3 | Source code | Secret leakage | Password/secret hard-code | High | Environment variable, `.env` di-ignore | Fixed |
| 4 | Container | Privilege escalation | Berjalan sebagai root | Medium | Non-root `appuser` | Fixed |
| 5 | Database | Unauthorized access | Dapat diakses tanpa kontrol | High | Hanya lewat aplikasi terotorisasi, DB di volume | Fixed |
| 6 | Sesi & form | CSRF | Form tanpa token | Medium | CSRF token, cookie HttpOnly/SameSite | Fixed |
| 7 | Aplikasi | Kebocoran info internal | Mode debug aktif | Medium | Gunicorn, debug dimatikan | Fixed |

## BAB 5 — Security Hardening
- **Authentication:** form login; password disimpan sebagai hash (Werkzeug); sesi di-reset saat login.
- **Authorization/RBAC:** dekorator `dosen_required`; mahasiswa mendapat 403 pada ubah status, hapus, dan `/admin`.
- **Least privilege:** mahasiswa → ajukan & lihat booking sendiri; dosen → kelola semua. Proses container hanya berhak menulis ke `/data`.
- **Secret management:** `SECRET_KEY` dan password seed dari env; aplikasi menolak start bila kosong; `.env` tidak masuk image/Git.
- **Container security:** image slim, non-root, `.dockerignore`, tanpa secret di image, versi dependency dipin. Opsional: `docker scout quickview konsultasi-dosen`.

## BAB 6 — Pengujian
| Test | Skenario | Hasil diharapkan |
|---|---|---|
| 1 | dosen1 + password benar | Login berhasil |
| 2 | dosen1 + password salah | Ditolak |
| 3 | mhs1 buka `/admin` | 403 ACCESS DENIED |
| 4 | `findstr /i "password" app.py` dan `docker history` | Tidak ada credential di source/image |
| 5 | `docker exec konsultasi whoami` | `appuser` |
| 6 | mhs2 login | Tidak melihat booking mhs1 |
| 7 | POST tanpa token CSRF | 400 ditolak |
| 8 | mhs1 buka `/admin/log`; dosen1 buka `/admin/log` | mhs1: 403; dosen1: melihat LOGIN_FAILED, ACCESS_DENIED, dst. |
Otomatis: `python -m pytest tests -v` → 10 passed. 📷 Screenshot tiap tes

## BAB 7 — Kesimpulan
Aplikasi berjalan di container dengan kontrol keamanan dasar terbukti lewat pengujian. **Keterbatasan:** tanpa HTTPS, tanpa rate limiting/lockout login, tanpa MFA, SQLite untuk skala kecil, belum ada manajemen pengguna lewat UI. **Pengembangan:** HTTPS via reverse proxy, MFA, rate limiting, vulnerability scanning di CI, database terpisah, notifikasi email.

## Zero Trust Mini Analysis
Prinsip "never trust, always verify": **Authentication** — setiap permintaan butuh sesi valid; **Authorization** — peran dicek di server pada setiap endpoint, bukan hanya disembunyikan di UI; **Least privilege** — mahasiswa hanya melihat datanya sendiri, container non-root; **Verification** — input divalidasi (topik, tanggal, jam, bentrok slot), CSRF token diverifikasi, password di-hash; **Monitoring/logging** — login berhasil/gagal, logout, akses ditolak, dan perubahan booking tercatat di tabel `activity_log` (dilihat dosen di halaman `/admin/log`) dan di console (`docker logs konsultasi`). Password tidak pernah dicatat.

## Jawaban Pertanyaan Analisis
1. **Authentication vs authorization:** authentication memastikan siapa pengguna (login); authorization menentukan apa yang boleh dilakukannya (dosen vs mahasiswa).
2. **Mengapa RBAC:** menyetujui jadwal adalah wewenang dosen; mahasiswa tidak boleh mengubah status atau melihat data mahasiswa lain.
3. **Risiko semua user admin:** mahasiswa bisa menyetujui sendiri jadwalnya, menghapus booking orang lain, dan melihat data pribadi; sulit dilacak.
4. **Risiko password di source code:** bocor lewat GitHub/image, siapa pun yang memegang kode punya akses, sulit diganti tanpa rilis ulang.
5. **Risiko container root:** jika aplikasi diretas, penyerang berhak tinggi di dalam container dan lebih mudah mencoba keluar ke host.
6. **Asset penting:** akun/kredensial, data booking (identitas dan topik konsultasi), source code & secret, container/image.
7. **Threat:** credential theft, unauthorized access/operation, secret leakage, privilege escalation, CSRF.
8. **Vulnerability:** tanpa autentikasi, hak akses sama, password hard-code, container root, form tanpa CSRF, mode debug.
9. **Pengurangan risiko:** login menutup akses anonim; RBAC & filter data membatasi aksi; env var mencegah kebocoran; non-root membatasi dampak kompromi; CSRF token mencegah aksi palsu; logging memungkinkan deteksi.
10. **Zero Trust:** lihat bagian Zero Trust di atas.
