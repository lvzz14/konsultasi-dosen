# FROM: image dasar minimal (slim) -> permukaan serangan lebih kecil
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# WORKDIR: direktori kerja di dalam container
WORKDIR /app

# COPY + RUN: install dependency lebih dulu agar layer cache efisien
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# COPY: hanya file aplikasi (yang lain dikecualikan oleh .dockerignore)
COPY app.py .
COPY templates ./templates
COPY static ./static

# RUN: buat user non-root dan folder data SQLite (least privilege)
RUN useradd --create-home --uid 10001 appuser \
    && mkdir /data && chown appuser:appuser /data
USER appuser

# EXPOSE: dokumentasi port aplikasi
EXPOSE 5000

# CMD: jalankan dengan gunicorn (bukan server debug Flask).
# Secret TIDAK ada di image; disuplai saat runtime lewat --env-file.
CMD ["gunicorn", "-b", "0.0.0.0:5000", "app:app"]
