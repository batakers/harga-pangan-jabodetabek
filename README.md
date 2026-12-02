# Harga Pangan Jabodetabek: Dashboard & Prediksi

> **Status:** sedang dikerjakan. README ini akan ditulis ulang di akhir proyek (lihat `docs/RENCANA.md`, Minggu 4).

## Masalah

Usaha kuliner dan katering di Jabodetabek sangat terpengaruh naik-turunnya harga bahan pokok seperti cabai, bawang, beras, dan telur. Proyek ini menjawab tiga pertanyaan:

1. Komoditas mana yang harganya paling tidak stabil?
2. Kapan harga biasanya naik (pola musiman, misalnya Ramadan/Lebaran dan akhir tahun)?
3. Berapa perkiraan harga 2–4 minggu ke depan, dan seberapa akurat perkiraan itu dibanding cara paling sederhana (baseline)?

## Data

- **Sumber utama:** Pusat Informasi Harga Pangan Strategis (PIHPS) Nasional, Bank Indonesia — https://www.bi.go.id/hargapangan
- **Cadangan:** rata-rata harga pangan bulanan dari Badan Pangan Nasional di https://data.go.id
- Detail cara mengambil data: `docs/SUMBER-DATA.md`

## Alur kerja

```
PIHPS  ->  src/download.py  ->  data/raw/*.json  ->  src/ingest.py  ->  data/processed/food_prices.csv
                                         |
                                   src/load_db.py
                                         v
                PostgreSQL: stg_food_prices -> (sql/02_transform.sql) -> star schema
                                         |
              +--------------------------+---------------------------+
              v                          v                           v
   sql/04_analysis.sql        Looker Studio (dashboard/)     src/forecast.py
```

## Struktur folder

```
.
├── CLAUDE.md            instruksi untuk Claude Code
├── README.md
├── requirements.txt
├── .env.example         contoh konfigurasi (salin jadi .env)
├── docs/
│   ├── RENCANA.md       rencana kerja 4 minggu + checklist
│   ├── SUMBER-DATA.md   cara mengambil data PIHPS
│   └── KUALITAS-DATA.md hasil cek kualitas data dan usulan penanganannya
├── data/
│   ├── raw/             file asli hasil unduhan (jangan diedit)
│   ├── interim/         hasil antara
│   └── processed/       data rapi siap dimuat ke database
├── sql/                 skema, transformasi, cek kualitas, analisis, view dashboard
├── src/                 script Python (download, ingest, load, forecast)
├── notebooks/           eksplorasi
├── dashboard/           catatan dan rancangan Looker Studio
└── reports/figures/     grafik untuk README/portofolio
```

## Cara menjalankan (Windows, PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # lalu isi DATABASE_URL

python -m src.download      # PIHPS -> data/raw/*.json (±1 jam, 50 file)
python -m src.ingest        # data/raw/ -> data/processed/food_prices.csv
python -m src.load_db       # CSV -> PostgreSQL
```

## Hasil

- Dashboard (Data Studio): https://datastudio.google.com/reporting/4c19decc-894d-482c-9d4b-63d30e3733ec

_Akan diisi: temuan utama dan evaluasi model._

## Sumber data

Data harga: Bank Indonesia, Pusat Informasi Harga Pangan Strategis (PIHPS) Nasional.
