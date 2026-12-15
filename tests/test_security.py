"""Pengujian keamanan otomatis. Jalankan: python -m pytest tests -v"""
import os, re, pathlib, tempfile
os.environ.update(SECRET_KEY="test-secret", DOSEN_PASSWORD="dsn-Test-1",
                  MHS1_PASSWORD="m1-Test-1", MHS2_PASSWORD="m2-Test-1",
                  DB_PATH=os.path.join(tempfile.mkdtemp(), "t.db"))
import pytest
from app import app

@pytest.fixture
def client():
    app.config["TESTING"] = True
    return app.test_client()

def token(c, path="/login"):
    return re.search(r'name="_csrf" value="(\w+)"', c.get(path).get_data(as_text=True)).group(1)

def login(c, u, p):
    return c.post("/login", data={"username": u, "password": p, "_csrf": token(c)}, follow_redirects=True)

def test1_login_berhasil(client):
    assert "Dashboard" in login(client, "dosen1", "dsn-Test-1").get_data(as_text=True)

def test2_password_salah_ditolak(client):
    assert "Username atau password salah" in login(client, "dosen1", "salah").get_data(as_text=True)

def test3_mahasiswa_akses_admin_ditolak(client):
    login(client, "mhs1", "m1-Test-1")
    r = client.get("/admin")
    assert r.status_code == 403 and "ACCESS DENIED" in r.get_data(as_text=True)

def test3b_tanpa_login_redirect(client):
    assert client.get("/admin").status_code == 302

def test4_tidak_ada_secret_hardcode():
    src = pathlib.Path(__file__).parent.parent.joinpath("app.py").read_text()
    assert not re.search(r'password\s*=\s*["\']', src, re.I)
    assert "os.environ.get" in src

def test5_mahasiswa_tidak_bisa_ubah_status(client):
    login(client, "mhs1", "m1-Test-1")
    r = client.post("/booking/1/status", data={"status": "Disetujui", "_csrf": token(client, "/")})
    assert r.status_code == 403

def test6_mahasiswa_hanya_lihat_booking_sendiri(client):
    login(client, "mhs1", "m1-Test-1")
    client.post("/booking/tambah", data={"topik": "RAHASIA-MHS1", "tanggal": "2099-01-01",
                "jam": "08:00", "_csrf": token(client, "/")})
    client.post("/logout", data={"_csrf": token(client, "/")})
    login(client, "mhs2", "m2-Test-1")
    assert "RAHASIA-MHS1" not in client.get("/").get_data(as_text=True)
    client.post("/logout", data={"_csrf": token(client, "/")})
    login(client, "dosen1", "dsn-Test-1")
    assert "RAHASIA-MHS1" in client.get("/").get_data(as_text=True)

def test7_csrf_wajib(client):
    login(client, "dosen1", "dsn-Test-1")
    assert client.post("/booking/1/hapus", data={}).status_code == 400

def test8_log_aktivitas_hanya_dosen(client):
    login(client, "mhs1", "m1-Test-1")
    assert client.get("/admin/log").status_code == 403
    client.post("/logout", data={"_csrf": token(client, "/")})
    login(client, "dosen1", "dsn-Test-1")
    page = client.get("/admin/log").get_data(as_text=True)
    assert "LOGIN_SUCCESS" in page and "ACCESS_DENIED" in page

def test9_password_tidak_masuk_log(client):
    login(client, "dosen1", "PasswordRahasia-XYZ")
    login(client, "dosen1", "dsn-Test-1")
    assert "PasswordRahasia-XYZ" not in client.get("/admin/log").get_data(as_text=True)

# ---------- Cooldown login (anti brute-force) ----------
def test10_cooldown_setelah_5_gagal(client, monkeypatch):
    import app as appmod
    waktu = [1_000_000.0]
    monkeypatch.setattr(appmod, "_now", lambda: waktu[0])
    # 4 gagal pertama: belum dikunci, ada info sisa percobaan
    for i in range(4):
        page = login(client, "mhs2", "salah").get_data(as_text=True)
        assert "Username atau password salah" in page
    assert "Sisa percobaan: 1" in page
    # gagal ke-5: dikunci
    r = client.post("/login", data={"username": "mhs2", "password": "salah", "_csrf": token(client)})
    assert "Terlalu banyak percobaan" in r.get_data(as_text=True)
    # saat dikunci, password BENAR pun ditolak (HTTP 429) dan tidak masuk
    r = client.post("/login", data={"username": "mhs2", "password": "m2-Test-1", "_csrf": token(client)})
    assert r.status_code == 429
    assert client.get("/", follow_redirects=False).status_code == 302
    # cooldown selesai -> bisa login dengan password benar
    waktu[0] += appmod.LOGIN_COOLDOWN_DETIK + 1
    assert "Dashboard" in login(client, "mhs2", "m2-Test-1").get_data(as_text=True)

def test11_cooldown_per_username(client, monkeypatch):
    import app as appmod
    waktu = [2_000_000.0]
    monkeypatch.setattr(appmod, "_now", lambda: waktu[0])
    for _ in range(5):
        login(client, "korban", "salah")
    # akun lain dari IP yang sama tidak ikut terkunci
    assert "Dashboard" in login(client, "dosen1", "dsn-Test-1").get_data(as_text=True)

def test12_kejadian_cooldown_tercatat_di_log(client):
    login(client, "dosen1", "dsn-Test-1")
    page = client.get("/admin/log").get_data(as_text=True)
    assert "LOGIN_LOCKED" in page and "LOGIN_BLOCKED" in page
