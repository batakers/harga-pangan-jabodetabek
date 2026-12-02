"""Forecasting harga harian untuk satu deret waktu (Minggu 4 di docs/RENCANA.md).

Rencana:
1. load_series(): ambil satu deret (komoditas x kota x jenis pasar) dari database.
2. Sisihkan 8 minggu terakhir sebagai data uji.
3. Baseline: naive (harga besok = harga hari ini) dan seasonal naive.
4. Model: ETS atau SARIMA dari statsmodels.
5. Bandingkan MAE dan MAPE model dengan baseline. Simpan grafik ke reports/figures/.

Catatan: PIHPS hanya mencatat di hari kerja. Tentukan cara menangani hari kosong
(misalnya frekuensi hari kerja "B" lalu forward-fill) dan tulis alasannya di README.

Status: kerangka. load_series() dan fungsi metrik sudah siap; sisanya diisi di Minggu 4.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sqlalchemy import text

from src.config import get_engine

SERIES_QUERY = text(
    """
    SELECT f.date, f.price
    FROM fact_daily_price f
    JOIN dim_commodity   c USING (commodity_id)
    JOIN dim_region      r USING (region_id)
    JOIN dim_market_type m USING (market_type_id)
    WHERE c.name = :commodity
      AND r.city = :city
      AND m.name = :market_type
    ORDER BY f.date
    """
)


def load_series(commodity: str, city: str, market_type: str = "traditional") -> pd.Series:
    """Ambil satu deret harga harian sebagai pd.Series dengan index tanggal."""
    with get_engine().connect() as conn:
        df = pd.read_sql(
            SERIES_QUERY,
            conn,
            params={"commodity": commodity, "city": city, "market_type": market_type},
            parse_dates=["date"],
        )
    if df.empty:
        raise ValueError(f"Tidak ada data untuk {commodity} / {city} / {market_type}")
    return df.set_index("date")["price"].astype(float)


def mae(actual: pd.Series, predicted: pd.Series) -> float:
    return float(np.mean(np.abs(actual - predicted)))


def mape(actual: pd.Series, predicted: pd.Series) -> float:
    return float(np.mean(np.abs((actual - predicted) / actual)) * 100)


def main() -> None:
    raise NotImplementedError("Diisi di Minggu 4 (lihat docs/RENCANA.md).")


if __name__ == "__main__":
    main()
