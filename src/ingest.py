"""Ubah file hasil unduhan PIHPS di data/raw/ menjadi satu CSV rapi.

Output: data/processed/food_prices.csv

Kontrak data rapi (satu baris = satu harga pada satu tanggal):
    date         tanggal (YYYY-MM-DD)
    commodity    nama komoditas termasuk kualitasnya, mis. "Cabai Merah Keriting"
    province     nama provinsi, mis. "DKI Jakarta"
    city         nama kabupaten/kota; kosong kalau data tingkat provinsi
    market_type  salah satu dari: traditional, modern, wholesale, producer
    market_name  nama pasar; kosong kalau data sudah berupa rata-rata
    price        harga dalam Rupiah (angka biasa, tanpa titik ribuan); kosong kalau tidak ada data
    unit         satuan harga, mis. "kg" atau "liter"
    source       "PIHPS"

Status: read_pihps_file() BELUM diimplementasikan. Format file ekspor PIHPS harus
dicek dulu dari satu file contoh (lihat docs/SUMBER-DATA.md dan docs/RENCANA.md Minggu 1).
validate() dan main() sudah siap dipakai.

Jalankan dari root proyek:  python -m src.ingest
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.config import DATA_PROCESSED, DATA_RAW

OUTPUT_FILE = DATA_PROCESSED / "food_prices.csv"

OUTPUT_COLUMNS = [
    "date",
    "commodity",
    "province",
    "city",
    "market_type",
    "market_name",
    "price",
    "unit",
    "source",
]

MARKET_TYPES = {"traditional", "modern", "wholesale", "producer"}

RAW_PATTERNS = ("*.xls", "*.xlsx", "*.htm", "*.html")


def read_pihps_file(path: Path) -> pd.DataFrame:
    """Baca satu file ekspor PIHPS dan kembalikan DataFrame sesuai kontrak di atas.

    Langkah yang kemungkinan dibutuhkan (pastikan dengan file contoh):
    1. Baca file: pd.read_excel(), pd.read_excel(engine="xlrd"), atau pd.read_html()
       kalau file "Excel"-nya ternyata tabel HTML.
    2. Buang baris judul di atas tabel.
    3. Kalau tanggal menjadi kolom (tabel lebar), ubah jadi tabel panjang dengan pd.melt().
    4. Parse tanggal berformat Indonesia dan harga yang memakai titik ribuan.
       Tanda "-" atau sel kosong jadi NaN, bukan 0.
    5. Isi province, city, market_type dari isi file atau dari nama file.
    """
    raise NotImplementedError(
        f"Belum bisa membaca {path.name}: implementasikan read_pihps_file() setelah "
        "memeriksa file contoh PIHPS (lihat docs/RENCANA.md Minggu 1)."
    )


def validate(df: pd.DataFrame) -> pd.DataFrame:
    """Pastikan data sesuai kontrak. Mengembalikan salinan yang kolom dan tipenya sudah rapi.

    Memunculkan ValueError yang berisi daftar semua masalah yang ditemukan.
    """
    missing = [col for col in OUTPUT_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Kolom wajib tidak ada: {missing}")

    df = df[OUTPUT_COLUMNS].copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["price"] = pd.to_numeric(df["price"], errors="coerce")

    problems = []

    for col in ("date", "commodity", "province", "market_type", "source"):
        n_empty = int(df[col].isna().sum())
        if n_empty:
            problems.append(f"{n_empty:,} baris dengan kolom '{col}' kosong atau tidak valid")

    unknown_types = set(df["market_type"].dropna().unique()) - MARKET_TYPES
    if unknown_types:
        problems.append(
            f"market_type tidak dikenal: {sorted(unknown_types)} (harus salah satu dari {sorted(MARKET_TYPES)})"
        )

    n_nonpositive = int((df["price"] <= 0).sum())
    if n_nonpositive:
        problems.append(
            f"{n_nonpositive:,} baris dengan harga <= 0 (data kosong harus NaN, bukan 0)"
        )

    key = ["date", "commodity", "province", "city", "market_type", "market_name"]
    n_duplicates = int(df.duplicated(subset=key).sum())
    if n_duplicates:
        problems.append(f"{n_duplicates:,} baris duplikat untuk kombinasi {key}")

    if problems:
        raise ValueError("Data belum lolos validasi:\n- " + "\n- ".join(problems))

    return df


def main() -> None:
    files = sorted({p for pattern in RAW_PATTERNS for p in DATA_RAW.glob(pattern)})
    if not files:
        print(f"Belum ada file data di {DATA_RAW}. Unduh dulu dari PIHPS (lihat docs/SUMBER-DATA.md).")
        return

    frames = []
    for path in files:
        frame = read_pihps_file(path)
        print(f"{path.name}: {len(frame):,} baris")
        frames.append(frame)

    data = validate(pd.concat(frames, ignore_index=True))
    data = data.sort_values(["commodity", "province", "city", "market_type", "date"])

    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    data.to_csv(OUTPUT_FILE, index=False, date_format="%Y-%m-%d")

    n_missing_price = int(data["price"].isna().sum())
    print(f"Tersimpan: {OUTPUT_FILE} ({len(data):,} baris, {n_missing_price:,} harga kosong)")


if __name__ == "__main__":
    main()
