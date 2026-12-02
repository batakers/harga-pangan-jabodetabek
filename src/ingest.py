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

Input (tampilan "Berdasarkan Daerah" PIHPS), dengan nama sesuai aturan di
data/raw/CATATAN_UNDUHAN.md. Keduanya berisi tabel lebar yang sama, jadi setelah dibaca
diproses dengan langkah yang sama. Format dijelaskan di docs/SUMBER-DATA.md.
    .json   hasil python -m src.download (endpoint JSON di balik tabel web) — sumber utama
    .xlsx   hasil tombol Download di browser — untuk unduh manual

Jalankan dari root proyek:  python -m src.ingest
"""
from __future__ import annotations

import json
import re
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

# .xls/.htm/.html belum didukung, tetapi tetap dicari supaya file seperti itu memunculkan error
# yang jelas, bukan diam-diam dilewati.
RAW_PATTERNS = ("*.json", "*.xlsx", "*.xls", "*.htm", "*.html")

# Kota Jabodetabek yang tersedia di PIHPS (lihat docs/SUMBER-DATA.md).
# Kunci = bagian {kab-kota} di nama file, nilai = (nama kota persis di PIHPS, provinsi).
CITIES = {
    "kota-jakarta-pusat": ("Kota Jakarta Pusat", "DKI Jakarta"),
    "kota-bogor": ("Kota Bogor", "Jawa Barat"),
    "kota-depok": ("Kota Depok", "Jawa Barat"),
    "kota-bekasi": ("Kota Bekasi", "Jawa Barat"),
    "kota-tangerang": ("Kota Tangerang", "Banten"),
}

# Satuan per kelompok komoditas. File Excel tidak menyimpan satuan; nilai ini diambil dari
# data referensi PIHPS (kolom "denomination"). Semuanya kg, termasuk minyak goreng.
UNIT_BY_GROUP = {
    "Beras": "kg",
    "Daging Ayam": "kg",
    "Daging Sapi": "kg",
    "Telur Ayam": "kg",
    "Bawang Merah": "kg",
    "Bawang Putih": "kg",
    "Cabai Merah": "kg",
    "Cabai Rawit": "kg",
    "Minyak Goreng": "kg",
    "Gula Pasir": "kg",
}

# pihps_{market_type}_{kab-kota}_{tanggal-mulai}_{tanggal-selesai}.xlsx
FILE_NAME_PATTERN = re.compile(
    r"pihps_(?P<market_type>[a-z]+)_(?P<city>[a-z0-9-]+)"
    r"_(?P<start>\d{4}-\d{2}-\d{2})_(?P<end>\d{4}-\d{2}-\d{2})"
)


def parse_file_name(path: Path) -> dict:
    """Ambil jenis pasar, kota, provinsi, dan periode dari nama file.

    Info ini harus dari nama file karena isi Excel PIHPS hanya tabel, tanpa metadata.
    """
    match = FILE_NAME_PATTERN.fullmatch(path.stem)
    if not match:
        raise ValueError(
            f"Nama file '{path.name}' tidak sesuai aturan "
            "pihps_{market_type}_{kab-kota}_{YYYY-MM-DD}_{YYYY-MM-DD}.xlsx "
            "(lihat data/raw/CATATAN_UNDUHAN.md)"
        )

    market_type = match["market_type"]
    if market_type not in MARKET_TYPES:
        raise ValueError(f"{path.name}: market_type '{market_type}' harus salah satu dari {sorted(MARKET_TYPES)}")

    if match["city"] not in CITIES:
        raise ValueError(f"{path.name}: kota '{match['city']}' belum ada di CITIES di src/ingest.py")
    city, province = CITIES[match["city"]]

    return {
        "market_type": market_type,
        "city": city,
        "province": province,
        "start_date": pd.Timestamp(match["start"]),
        "end_date": pd.Timestamp(match["end"]),
    }


def parse_price(values: pd.Series) -> pd.Series:
    """Ubah teks harga PIHPS jadi angka: "13,550" -> 13550.0, "-" atau kosong -> NaN.

    Harga Rupiah di PIHPS selalu bilangan bulat dengan koma sebagai pemisah ribuan. Teks lain
    memunculkan ValueError, termasuk "12.500": kalau dibiarkan, pandas membacanya sebagai 12,5.
    """
    cleaned = values.str.strip().str.replace(",", "", regex=False)
    cleaned = cleaned.mask(cleaned.isin(["-", ""]))

    unreadable = cleaned.notna() & ~cleaned.str.fullmatch(r"\d+", na=False)
    if unreadable.any():
        examples = sorted(values[unreadable].unique())[:5]
        raise ValueError(f"Ada harga yang tidak bisa dibaca, contoh: {examples}")
    return pd.to_numeric(cleaned)


def read_excel_table(path: Path) -> pd.DataFrame:
    """Excel dari tombol Download: kolom No, Komoditas (Rp), lalu satu kolom per tanggal "03/ 01/ 2022".

    Semua sel dibaca sebagai teks. Kita yang menentukan cara mengubahnya jadi angka/tanggal,
    bukan tebakan otomatis pandas.
    """
    raw = pd.read_excel(path, dtype=str)
    if list(raw.columns[:2]) != ["No", "Komoditas (Rp)"]:
        raise ValueError(f"{path.name}: header tidak dikenal {list(raw.columns[:2])}")
    return raw.rename(columns={"No": "row_number", "Komoditas (Rp)": "commodity"})


def read_json_table(path: Path) -> pd.DataFrame:
    """JSON dari src/download.py: {"data": [{"no": "I", "name": "Beras", "level": 1, "03/01/2022": "13,550", ...}]}.

    Isinya baris yang sama dengan tabel Excel. Bedanya: "no" berupa angka untuk varian (teks
    romawi untuk kelompok), dan ada kolom "level" (1 = kelompok, 2 = varian) yang tidak dipakai
    karena informasinya sama dengan "no".
    """
    rows = json.loads(path.read_text(encoding="utf-8"))["data"]
    raw = pd.DataFrame(rows)
    if list(raw.columns[:3]) != ["no", "name", "level"]:
        raise ValueError(f"{path.name}: kolom JSON tidak dikenal {list(raw.columns[:3])}")
    raw = raw.drop(columns="level").rename(columns={"no": "row_number", "name": "commodity"})
    raw["row_number"] = raw["row_number"].astype(str)
    return raw


READERS = {".json": read_json_table, ".xlsx": read_excel_table}


def read_pihps_file(path: Path) -> pd.DataFrame:
    """Baca satu file PIHPS (tabel lebar) dan ubah jadi tabel panjang sesuai kontrak."""
    reader = READERS.get(path.suffix.lower())
    if reader is None:
        raise ValueError(f"{path.name}: format belum didukung, hanya {sorted(READERS)}")
    meta = parse_file_name(path)

    # 1. Baca tabel lebar: kolom row_number, commodity, lalu satu kolom per tanggal (semua teks).
    raw = reader(path)
    raw["row_number"] = raw["row_number"].str.strip()
    raw["commodity"] = raw["commodity"].str.strip()  # mis. "Cabai Merah Keriting " ada spasi di ujung

    # 2. Baris bertingkat: angka romawi = kelompok (rata-rata), angka biasa = varian.
    #    Simpan nama kelompok untuk tiap varian (perlu untuk satuan), lalu buang baris kelompok
    #    supaya harganya tidak terhitung dua kali.
    is_group = raw["row_number"].str.fullmatch(r"[IVXLC]+")
    is_item = raw["row_number"].str.fullmatch(r"\d+")
    if not (is_group | is_item).all():
        odd = raw.loc[~(is_group | is_item), "row_number"].tolist()
        raise ValueError(f"{path.name}: nilai kolom No tidak dikenal: {odd}")
    raw["commodity_group"] = raw["commodity"].where(is_group).ffill()
    items = raw[is_item].drop(columns="row_number")

    # 3. Tabel lebar -> panjang: satu baris per komoditas per tanggal.
    long = items.melt(
        id_vars=["commodity", "commodity_group"], var_name="raw_date", value_name="raw_price"
    )

    # 4. Tanggal "03/ 01/ 2022" (Excel) atau "03/01/2022" (JSON) -> 2022-01-03. Format ditulis
    #    eksplisit supaya 03/01 tidak terbaca sebagai 1 Maret. Tanggal harus ada di dalam periode
    #    yang tertulis di nama file.
    long["date"] = pd.to_datetime(long["raw_date"].str.replace(" ", "", regex=False), format="%d/%m/%Y")
    outside = ~long["date"].between(meta["start_date"], meta["end_date"])
    if outside.any():
        raise ValueError(
            f"{path.name}: ada tanggal di luar periode nama file, "
            f"mis. {long.loc[outside, 'date'].min():%Y-%m-%d}. Nama file salah?"
        )

    # 5. Harga
    long["price"] = parse_price(long["raw_price"])

    # 6. Satuan dari kelompok komoditas
    unknown_groups = set(long["commodity_group"]) - set(UNIT_BY_GROUP)
    if unknown_groups:
        raise ValueError(f"{path.name}: kelompok komoditas tanpa satuan: {sorted(unknown_groups)}")
    long["unit"] = long["commodity_group"].map(UNIT_BY_GROUP)

    # 7. Kolom dari nama file. market_name kosong karena PIHPS memberi rata-rata semua pasar.
    long["province"] = meta["province"]
    long["city"] = meta["city"]
    long["market_type"] = meta["market_type"]
    long["market_name"] = pd.NA
    long["source"] = "PIHPS"

    return long[OUTPUT_COLUMNS]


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
