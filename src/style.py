"""Gaya visual bersama: grafik README (src/forecast.py) dan halaman web interaktif (src/build_site.py).

Palet kategorikal divalidasi dengan dataviz skill (mode terang): biru, oranye, hijau toska, kuning,
dalam urutan tetap. Warna mengikuti entitas (model, jenis pasar), bukan peringkat, jadi model yang
sama selalu berwarna sama di semua grafik. Kontras hijau toska dan kuning terhadap latar terang
di bawah 3:1, jadi garis juga diberi label langsung dan gaya garis berbeda, dan angkanya tersedia
di CSV atau tabel.
"""
from __future__ import annotations

import math

import pandas as pd

SURFACE = "#fcfcfb"      # latar grafik
TEXT = "#0b0b0b"         # teks utama, garis harga aktual
TEXT_2 = "#52514e"       # teks sekunder: subjudul, sumbu, catatan
GRID = "#e4e3de"         # garis bantu
SHADE = "#f0efec"        # bidang sorotan (periode uji, periode prediksi)
CATEGORICAL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]

MODEL_COLORS = dict(zip(["naive", "seasonal_naive", "ets", "arima_fourier"], CATEGORICAL))
MODEL_STYLES = {"naive": "--", "seasonal_naive": ":", "ets": "-.", "arima_fourier": "-"}
MARKET_COLORS = {"traditional": CATEGORICAL[0], "modern": CATEGORICAL[1]}

# Font berurutan: dipakai yang pertama tersedia. DejaVu Sans selalu ada di matplotlib.
MPL_FONTS = ["Segoe UI", "Roboto", "DejaVu Sans"]
SOURCE_NOTE = "Sumber: PIHPS Nasional, Bank Indonesia  ·  github.com/batakers/harga-pangan-jabodetabek"
MONTHS_ID = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


MONTHS_ID_FULL = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September",
                  "Oktober", "November", "Desember"]

# Nama pendek untuk label grafik (nama lengkap PIHPS terlalu panjang untuk sumbu di layar HP).
SHORT_COMMODITY = {
    "Bawang Merah Ukuran Sedang": "Bawang merah",
    "Bawang Putih Ukuran Sedang": "Bawang putih",
    "Beras Kualitas Bawah I": "Beras bawah I",
    "Beras Kualitas Bawah II": "Beras bawah II",
    "Beras Kualitas Medium I": "Beras medium I",
    "Beras Kualitas Medium II": "Beras medium II",
    "Beras Kualitas Super I": "Beras super I",
    "Beras Kualitas Super II": "Beras super II",
    "Cabai Merah Besar": "Cabai merah besar",
    "Cabai Merah Keriting": "Cabai merah keriting",
    "Cabai Rawit Hijau": "Cabai rawit hijau",
    "Cabai Rawit Merah": "Cabai rawit merah",
    "Daging Ayam Ras Segar": "Daging ayam ras",
    "Daging Sapi Kualitas 1": "Daging sapi 1",
    "Daging Sapi Kualitas 2": "Daging sapi 2",
    "Gula Pasir Kualitas Premium": "Gula pasir premium",
    "Gula Pasir Lokal": "Gula pasir lokal",
    "Minyak Goreng Curah": "Minyak goreng curah",
    "Minyak Goreng Kemasan Bermerk 1": "Minyak kemasan 1",
    "Minyak Goreng Kemasan Bermerk 2": "Minyak kemasan 2",
    "Telur Ayam Ras Segar": "Telur ayam ras",
}


def short_commodity(name: str) -> str:
    return SHORT_COMMODITY.get(name, name)


def rp(value: float, step: int = 1, mode: str = "nearest") -> str:
    """Rupiah gaya Indonesia, dibulatkan ke kelipatan `step`: rp(64530) -> 'Rp64.530'.
    mode 'down'/'up' untuk batas bawah/atas rentang, supaya pembulatan tidak mempersempit rentang."""
    if mode == "down":
        rounded = math.floor(value / step) * step
    elif mode == "up":
        rounded = math.ceil(value / step) * step
    else:
        rounded = math.floor(value / step + 0.5) * step
    return "Rp" + f"{int(rounded):,}".replace(",", ".")


def pct(value: float, decimals: int = 1, sign: bool = False) -> str:
    """Persen dengan koma desimal: pct(13.0) -> '13,0%', pct(4, sign=True) -> '+4,0%'."""
    text = f"{value:+.{decimals}f}" if sign else f"{value:.{decimals}f}"
    return text.replace(".", ",").replace("-", "−") + "%"


def date_id(ts) -> str:
    """Tanggal gaya Indonesia: '27 Nov 2026'."""
    ts = pd.Timestamp(ts)
    return f"{ts.day} {MONTHS_ID[ts.month - 1]} {ts.year}"
