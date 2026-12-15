"""Reservasi Konsultasi Dosen Pembimbing - Secure Containerized Application.

Role:
  mahasiswa (user) : membuat booking, melihat booking MILIKNYA sendiri
  dosen    (admin) : melihat semua booking, setujui/tolak, hapus, panel /admin
"""
import logging
import os
import re
import secrets
import sqlite3
import time
from datetime import date, datetime, timedelta, timezone
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for)
from markupsafe import Markup
from werkzeug.security import check_password_hash, generate_password_hash

# ---------- Konfigurasi: semua secret dari environment variable ----------
DB_PATH = os.environ.get("DB_PATH", "/data/konsultasi.db")
SECRET_KEY = os.environ.get("SECRET_KEY")
DOSEN_PASSWORD = os.environ.get("DOSEN_PASSWORD")
MHS1_PASSWORD = os.environ.get("MHS1_PASSWORD")
MHS2_PASSWORD = os.environ.get("MHS2_PASSWORD")
# Pembatasan percobaan login (anti brute-force). Bisa diubah lewat environment variable.
MAX_LOGIN_GAGAL = int(os.environ.get("MAX_LOGIN_GAGAL", "5"))
LOGIN_COOLDOWN_DETIK = int(os.environ.get("LOGIN_COOLDOWN_DETIK", "60"))
LOGIN_WINDOW_DETIK = 15 * 60  # percobaan gagal yang lebih lama dari ini dianggap kedaluwarsa
if not all([SECRET_KEY, DOSEN_PASSWORD, MHS1_PASSWORD, MHS2_PASSWORD]):
    raise RuntimeError(
        "SECRET_KEY, DOSEN_PASSWORD, MHS1_PASSWORD, MHS2_PASSWORD wajib di-set via environment variable")

app = Flask(__name__)
app.config.update(
    SECRET_KEY=SECRET_KEY,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

# ---------- Logging (Zero Trust: monitoring) ----------
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("konsultasi")


WIB = timezone(timedelta(hours=7))


def catat(event, detail="", user=None, level=logging.INFO):
    """Catat aktivitas ke console (docker logs) DAN tabel activity_log (tampil di /admin/log).
    Jangan pernah memasukkan password ke detail."""
    user = (user or session.get("user") or "anonim")[:50]
    detail = detail[:200]
    ip = request.remote_addr or "-"
    log.log(level, "%s user=%s ip=%s %s", event, user, ip, detail)
    db = get_db()
    db.execute("INSERT INTO activity_log(waktu,username,event,detail,ip) VALUES(?,?,?,?,?)",
               (datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S"), user, event, detail, ip))
    db.commit()

JAM_SLOT = ["08:00", "09:00", "10:00", "11:00", "13:00", "14:00", "15:00"]
STATUS_VALID = ["Disetujui", "Ditolak"]


# ---------- Database ----------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('dosen','mahasiswa')));
        CREATE TABLE IF NOT EXISTS bookings(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mahasiswa TEXT NOT NULL,
            topik TEXT NOT NULL,
            tanggal TEXT NOT NULL,
            jam TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Menunggu',
            catatan_dosen TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS activity_log(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            waktu TEXT NOT NULL,
            username TEXT NOT NULL,
            event TEXT NOT NULL,
            detail TEXT DEFAULT '',
            ip TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS login_attempts(
            kunci TEXT PRIMARY KEY,
            gagal INTEGER NOT NULL DEFAULT 0,
            terakhir REAL NOT NULL DEFAULT 0,
            terkunci_sampai REAL NOT NULL DEFAULT 0);
        """
    )
    seed = (("dosen1", DOSEN_PASSWORD, "dosen"),
            ("mhs1", MHS1_PASSWORD, "mahasiswa"),
            ("mhs2", MHS2_PASSWORD, "mahasiswa"))
    for username, pwd, role in seed:
        if not db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            db.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                       (username, generate_password_hash(pwd), role))
    db.commit()
    db.close()


# ---------- Authentication & Authorization (RBAC) ----------
def login_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if "user" not in session:
            return redirect(url_for("login"))
        return f(*a, **kw)
    return wrapper


def dosen_required(f):
    """RBAC: hanya role dosen (admin)."""
    @wraps(f)
    @login_required
    def wrapper(*a, **kw):
        if session.get("role") != "dosen":
            catat("ACCESS_DENIED", f"path={request.path}", level=logging.WARNING)
            abort(403)
        return f(*a, **kw)
    return wrapper


# ---------- Ikon SVG (menggantikan emoji; inline agar sesuai CSP) ----------
_ICONS = {
    "cap": '<path d="M22 10 12 5 2 10l10 5 10-5z"/><path d="M6 12v5c3 2 9 2 12 0v-5"/>',
    "calendar": '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
    "calendar-check": '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18m-11 5 2 2 4-4"/>',
    "check-circle": '<circle cx="12" cy="12" r="10"/><path d="m8 12 3 3 5-6"/>',
    "check": '<path d="m5 12 5 5L20 7"/>',
    "x": '<path d="M6 6l12 12M18 6 6 18"/>',
    "x-circle": '<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6m0-6 6 6"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "lock": '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "shield": '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/><path d="m9 12 2 2 4-4"/>',
    "pencil": '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
    "users": '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8"/>',
    "activity": '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
    "logout": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
    "alert": '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4m0 4h.01"/>',
    "trash": '<path d="M3 6h18M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2m3 0-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>',
    "eye": '<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8S1 12 1 12z"/><circle cx="12" cy="12" r="3"/>',
    "inbox": '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.5 5.1 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.5-6.9A2 2 0 0 0 16.7 4H7.3a2 2 0 0 0-1.8 1.1z"/>',
    "send": '<path d="m22 2-11 11M22 2l-7 20-4-9-9-4z"/>',
    "home": '<path d="m3 11 9-8 9 8v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "filter": '<path d="M22 3H2l8 9.5V19l4 2v-8.5z"/>',
    "arrow-left": '<path d="M19 12H5m7-7-7 7 7 7"/>',
}


def icon(name, size=18):
    return Markup(
        f'<svg class="ic" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true">{_ICONS[name]}</svg>')


app.jinja_env.globals["icon"] = icon


# ---------- CSRF & security header ----------
def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def verify_csrf():
    if request.method == "POST" and request.form.get("_csrf") != session.get("_csrf"):
        abort(400)


@app.after_request
def security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'"
    return resp


@app.errorhandler(403)
def forbidden(_e):
    return render_template("403.html"), 403


# ---------- Cooldown login (anti brute-force) ----------
def _now():
    return time.time()


def _kunci_login(username):
    """Percobaan dihitung per kombinasi IP + username (username yang tidak ada juga dihitung,
    agar penyerang tidak bisa membedakan username valid)."""
    return f"{request.remote_addr or '-'}|{username.lower()[:50]}"


def sisa_cooldown(kunci):
    """Detik tersisa sebelum boleh mencoba login lagi (0 = tidak sedang dikunci)."""
    row = get_db().execute("SELECT terkunci_sampai FROM login_attempts WHERE kunci=?",
                           (kunci,)).fetchone()
    if not row:
        return 0
    return max(0, int(row["terkunci_sampai"] - _now() + 0.999))


def catat_gagal(kunci):
    """Tambah hitungan gagal. Return (jumlah_gagal, sisa_kunci_detik)."""
    db, now = get_db(), _now()
    row = db.execute("SELECT gagal, terakhir FROM login_attempts WHERE kunci=?", (kunci,)).fetchone()
    gagal = 1 if (not row or now - row["terakhir"] > LOGIN_WINDOW_DETIK) else row["gagal"] + 1
    lock_until = 0
    if gagal >= MAX_LOGIN_GAGAL:
        lock_until, gagal = now + LOGIN_COOLDOWN_DETIK, 0
    db.execute("INSERT INTO login_attempts(kunci,gagal,terakhir,terkunci_sampai) VALUES(?,?,?,?) "
               "ON CONFLICT(kunci) DO UPDATE SET gagal=excluded.gagal, terakhir=excluded.terakhir, "
               "terkunci_sampai=excluded.terkunci_sampai", (kunci, gagal, now, lock_until))
    db.commit()
    return gagal, (LOGIN_COOLDOWN_DETIK if lock_until else 0)


def reset_gagal(kunci):
    get_db().execute("DELETE FROM login_attempts WHERE kunci=?", (kunci,))
    get_db().commit()


# ---------- Routes ----------
@app.route("/login", methods=["GET", "POST"])
def login():
    cooldown = 0
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        kunci = _kunci_login(username)
        cooldown = sisa_cooldown(kunci)
        if cooldown:
            # Sedang dikunci: password TIDAK diperiksa sama sekali (walau benar).
            catat("LOGIN_BLOCKED", f"cooldown {cooldown} detik tersisa", user=username or "anonim",
                  level=logging.WARNING)
            flash(f"Terlalu banyak percobaan gagal. Coba lagi dalam {cooldown} detik.", "error")
            return render_template("login.html", cooldown=cooldown), 429
        row = get_db().execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if row and check_password_hash(row["password_hash"], password):
            reset_gagal(kunci)
            session.clear()
            session["user"], session["role"] = row["username"], row["role"]
            catat("LOGIN_SUCCESS", f"role={row['role']}")
            return redirect(url_for("dashboard"))
        catat("LOGIN_FAILED", "username atau password salah", user=username or "anonim",
              level=logging.WARNING)
        gagal, kunci_detik = catat_gagal(kunci)
        if kunci_detik:
            cooldown = kunci_detik
            catat("LOGIN_LOCKED", f"{MAX_LOGIN_GAGAL}x gagal, cooldown {kunci_detik} detik",
                  user=username or "anonim", level=logging.WARNING)
            flash(f"Terlalu banyak percobaan gagal. Coba lagi dalam {kunci_detik} detik.", "error")
        else:
            sisa = MAX_LOGIN_GAGAL - gagal
            flash(f"Username atau password salah. Sisa percobaan: {sisa}", "error")
    return render_template("login.html", cooldown=cooldown)


@app.route("/logout", methods=["POST"])
def logout():
    catat("LOGOUT")
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def dashboard():
    db = get_db()
    if session["role"] == "dosen":
        rows = db.execute("SELECT * FROM bookings ORDER BY tanggal, jam").fetchall()
    else:
        # Least privilege: mahasiswa hanya melihat booking miliknya sendiri
        rows = db.execute("SELECT * FROM bookings WHERE mahasiswa=? ORDER BY tanggal, jam",
                          (session["user"],)).fetchall()
    stat = {s: sum(1 for r in rows if r["status"] == s) for s in ("Menunggu", "Disetujui", "Ditolak")}
    return render_template("dashboard.html", bookings=rows, stat=stat,
                           jam_slot=JAM_SLOT, today=date.today().isoformat())


@app.route("/booking/tambah", methods=["POST"])
@login_required
def tambah_booking():
    if session["role"] != "mahasiswa":
        abort(403)
    topik = request.form.get("topik", "").strip()
    tanggal = request.form.get("tanggal", "")
    jam = request.form.get("jam", "")
    if (not topik or len(topik) > 200 or jam not in JAM_SLOT
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", tanggal) or tanggal < date.today().isoformat()):
        flash("Input tidak valid (cek topik, tanggal, dan jam)", "error")
        return redirect(url_for("dashboard"))
    db = get_db()
    bentrok = db.execute(
        "SELECT 1 FROM bookings WHERE tanggal=? AND jam=? AND status!='Ditolak'", (tanggal, jam)).fetchone()
    if bentrok:
        flash("Slot sudah dipesan, pilih waktu lain", "error")
        return redirect(url_for("dashboard"))
    db.execute("INSERT INTO bookings(mahasiswa,topik,tanggal,jam) VALUES(?,?,?,?)",
               (session["user"], topik, tanggal, jam))
    db.commit()
    catat("BOOKING_CREATED", f"tanggal={tanggal} jam={jam}")
    flash("Booking dikirim, menunggu persetujuan dosen", "ok")
    return redirect(url_for("dashboard"))


@app.route("/booking/<int:bid>/status", methods=["POST"])
@dosen_required
def ubah_status(bid):
    status = request.form.get("status")
    catatan = request.form.get("catatan", "").strip()[:300]
    if status not in STATUS_VALID:
        abort(400)
    db = get_db()
    db.execute("UPDATE bookings SET status=?, catatan_dosen=? WHERE id=?", (status, catatan, bid))
    db.commit()
    catat("BOOKING_" + status.upper(), f"id={bid}")
    return redirect(url_for("dashboard"))


@app.route("/booking/<int:bid>/hapus", methods=["POST"])
@dosen_required
def hapus_booking(bid):
    db = get_db()
    db.execute("DELETE FROM bookings WHERE id=?", (bid,))
    db.commit()
    catat("BOOKING_DELETED", f"id={bid}")
    return redirect(url_for("dashboard"))


@app.route("/admin")
@dosen_required
def admin():
    users = get_db().execute("SELECT username, role FROM users").fetchall()
    return render_template("admin.html", users=users)


@app.route("/admin/log")
@dosen_required
def admin_log():
    event = request.args.get("event", "")
    db = get_db()
    if event:
        rows = db.execute("SELECT * FROM activity_log WHERE event=? ORDER BY id DESC LIMIT 200",
                          (event,)).fetchall()
    else:
        rows = db.execute("SELECT * FROM activity_log ORDER BY id DESC LIMIT 200").fetchall()
    events = [r["event"] for r in db.execute("SELECT DISTINCT event FROM activity_log ORDER BY event")]
    return render_template("log.html", logs=rows, events=events, pilih=event)


init_db()

if __name__ == "__main__":
    # Hanya untuk pengembangan lokal. Di container dipakai gunicorn (debug mati).
    app.run(host="127.0.0.1", port=5000)
