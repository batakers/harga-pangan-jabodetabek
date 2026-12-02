"""Konfigurasi proyek: lokasi folder dan koneksi database (dibaca dari file .env)."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
DATA_RAW = ROOT / "data" / "raw"
DATA_INTERIM = ROOT / "data" / "interim"
DATA_PROCESSED = ROOT / "data" / "processed"
SQL_DIR = ROOT / "sql"
FIGURES_DIR = ROOT / "reports" / "figures"

load_dotenv(ROOT / ".env")


def get_database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL belum diisi. Salin .env.example menjadi .env, lalu isi connection string database."
        )
    return url


def get_engine():
    """Buat SQLAlchemy engine untuk PostgreSQL memakai driver psycopg 3."""
    from sqlalchemy import create_engine

    url = get_database_url()
    # Neon dan layanan lain biasanya memberi URL "postgresql://" atau "postgres://".
    # SQLAlchemy perlu tahu driver yang dipakai, jadi ubah ke "postgresql+psycopg://".
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
            break
    return create_engine(url)
