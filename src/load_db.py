"""Muat data/processed/food_prices.csv ke PostgreSQL.

Langkah:
1. Buat tabel kalau belum ada        (sql/01_schema.sql)
2. Kosongkan staging, lalu isi dari CSV (tabel stg_food_prices)
3. Pindahkan ke star schema, isi tabel referensi, buat v_daily_price (sql/02_transform.sql)
4. Buat ulang view dashboard          (sql/05_dashboard_views.sql)

03 (cek kualitas) dan 04 (analysis) tidak dijalankan di sini: keduanya hanya SELECT untuk dibaca.

Semua langkah berjalan dalam satu transaksi: kalau satu gagal, tidak ada yang berubah.

Jalankan dari root proyek:  python -m src.load_db
"""
from __future__ import annotations

import pandas as pd
from sqlalchemy import text

from src.config import SQL_DIR, get_engine
from src.ingest import OUTPUT_COLUMNS, OUTPUT_FILE


def run_sql_file(conn, filename: str) -> None:
    """Jalankan semua perintah di satu file SQL."""
    sql = (SQL_DIR / filename).read_text(encoding="utf-8")
    # no_parameters: kirim SQL apa adanya. Tanpa ini, psycopg membaca tanda persen
    # (di komentar atau LIKE 'x%') sebagai placeholder parameter dan gagal.
    conn.exec_driver_sql(sql, execution_options={"no_parameters": True})


def main() -> None:
    if not OUTPUT_FILE.exists():
        print(f"{OUTPUT_FILE} belum ada. Jalankan dulu: python -m src.ingest")
        return

    df = pd.read_csv(OUTPUT_FILE, parse_dates=["date"])[OUTPUT_COLUMNS]
    engine = get_engine()

    with engine.begin() as conn:
        run_sql_file(conn, "01_schema.sql")
        conn.execute(text("TRUNCATE stg_food_prices"))
        df.to_sql(
            "stg_food_prices",
            conn,
            if_exists="append",
            index=False,
            method="multi",
            chunksize=5000,
        )
        run_sql_file(conn, "02_transform.sql")
        run_sql_file(conn, "05_dashboard_views.sql")

        n_staging, n_fact = conn.execute(
            text(
                "SELECT (SELECT COUNT(*) FROM stg_food_prices), "
                "(SELECT COUNT(*) FROM fact_daily_price)"
            )
        ).one()

    print(f"Staging: {n_staging:,} baris | fact_daily_price: {n_fact:,} baris")


if __name__ == "__main__":
    main()
