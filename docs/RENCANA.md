# Rencana Kerja — 4 Minggu

Batas waktu per item sengaja dibuat ketat. Tujuannya proyek **selesai dan bisa ditunjukkan**, bukan sempurna. Kalau satu minggu molor, potong cakupan (misalnya kurangi komoditas), jangan tambah waktu.

## Cakupan awal (MVP)

Mulai kecil dulu. Perluas hanya kalau semuanya sudah jalan.

| Aspek | MVP | Kalau ada waktu |
|---|---|---|
| Komoditas | 5: beras, cabai merah, cabai rawit, bawang merah, telur ayam ras | 10 komoditas strategis |
| Wilayah | DKI Jakarta + kota/kabupaten Bodetabek yang tersedia di PIHPS | Bandingkan dengan provinsi lain |
| Jenis pasar | Pasar tradisional + pasar modern | Pedagang besar |
| Periode | Januari 2022 – sekarang, laporan harian | Sejak data tersedia |

Catatan: daftar kota yang benar-benar tersedia di PIHPS harus dicek dulu (Minggu 1). Sesuaikan tabel ini dengan kenyataannya.

## Minggu 1 — Data

- [x] Buat virtual env, install `requirements.txt`, salin `.env.example` jadi `.env`
- [ ] `git init`, buat repo GitHub publik, commit pertama
- [ ] Buka PIHPS, cek komoditas, kota, dan jenis pasar yang tersedia → perbarui tabel cakupan di atas
- [ ] Unduh **satu** file contoh → simpan di `data/raw/` → catat di `data/raw/CATATAN_UNDUHAN.md`
- [ ] Periksa format file contoh (kolom, baris judul, format tanggal, format angka, sel kosong)
- [ ] Implementasikan `read_pihps_file()` di `src/ingest.py` sampai file contoh lolos `validate()`
- [ ] Unduh sisa file sesuai cakupan, lalu jalankan `python -m src.ingest`

**Selesai kalau:** `data/processed/food_prices.csv` ada dan lolos validasi.

## Minggu 2 — SQL

- [ ] Buat database di Neon, isi `DATABASE_URL` di `.env`
- [ ] Jalankan `python -m src.load_db` (skema + muat staging + transformasi ke star schema)
- [ ] Jalankan `sql/03_quality_checks.sql`, catat temuan (tanggal kosong, lonjakan aneh, duplikat)
- [ ] Jawab pertanyaan di `sql/04_analysis.sql` (tulis sendiri dengan bantuan Claude Code)
- [ ] Tulis 3–5 temuan utama dalam kalimat biasa di bagian bawah `sql/04_analysis.sql`

**Selesai kalau:** setiap pertanyaan analisis punya query yang jalan dan satu kalimat jawaban.

## Minggu 3 — Dashboard

- [ ] Buat view/tabel ringkas untuk dashboard (lihat `dashboard/README.md`)
- [ ] Hubungkan Looker Studio ke data (langsung ke PostgreSQL atau lewat Google Sheets)
- [ ] Halaman 1: ringkasan (harga terkini, perubahan 30 hari, komoditas paling fluktuatif)
- [ ] Halaman 2: tren dan pola musiman per komoditas, dengan filter wilayah dan jenis pasar
- [ ] Minta satu orang awam mencoba dashboard. Perbaiki bagian yang membuatnya bingung

**Selesai kalau:** dashboard bisa dibuka lewat tautan publik.

## Minggu 4 — Forecasting dan publikasi

- [ ] Pilih 1–2 deret waktu (misalnya cabai merah, pasar tradisional, DKI Jakarta)
- [ ] Sisihkan 8 minggu terakhir sebagai data uji
- [ ] Baseline: naive (harga besok = harga hari ini) dan seasonal naive
- [ ] Model: ETS atau SARIMA (`statsmodels`). Bandingkan MAE dan MAPE dengan baseline secara jujur
- [ ] Simpan grafik hasil di `reports/figures/`
- [ ] Tulis ulang `README.md`: masalah → data → pendekatan → temuan → keterbatasan → tautan dashboard
- [ ] Pertimbangkan README versi bahasa Inggris untuk recruiter
- [ ] Tambahkan proyek ke website portofolio

**Selesai kalau:** repo GitHub publik berisi README final, dan dashboard bisa dibuka dari tautan di README.
