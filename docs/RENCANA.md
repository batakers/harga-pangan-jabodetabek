# Rencana Kerja — 4 Minggu

Batas waktu per item sengaja dibuat ketat. Tujuannya proyek **selesai dan bisa ditunjukkan**, bukan sempurna. Kalau satu minggu molor, potong cakupan (misalnya kurangi komoditas), jangan tambah waktu.

## Cakupan awal (MVP)

Mulai kecil dulu. Perluas hanya kalau semuanya sudah jalan.

| Aspek | MVP | Kalau ada waktu |
|---|---|---|
| Komoditas | 5 kelompok = 12 varian di PIHPS: beras (6 kualitas), cabai merah (besar, keriting), cabai rawit (hijau, merah), bawang merah ukuran sedang, telur ayam ras segar | 10 kelompok strategis (21 varian) |
| Wilayah | 5 kota: Kota Jakarta Pusat, Kota Bogor, Kota Depok, Kota Bekasi, Kota Tangerang | Bandingkan dengan kota lain di Jawa Barat/Banten |
| Jenis pasar | Pasar tradisional + pasar modern | Pedagang besar |
| Periode | Januari 2022 – sekarang, laporan harian | Sejak data tersedia |

Catatan hasil cek PIHPS (2 Des 2026):
- Hanya 5 kota Jabodetabek di atas yang ada, sama untuk pasar tradisional dan modern. **Tidak ada**: Jakarta Utara/Barat/Selatan/Timur, Kab. Bogor, Kab. Bekasi, Kab. Tangerang, Kota Tangerang Selatan. Jadi "DKI Jakarta" di proyek ini diwakili oleh Kota Jakarta Pusat saja. Tulis ini di bagian keterbatasan README.
- Rentang maksimal per unduhan: **1 tahun** (5 tahun sekaligus tidak selesai). Data mulai 2022 tersedia. Tanggal data paling awal belum dicek karena tidak dibutuhkan untuk MVP.
- Endpoint selalu mengembalikan semua komoditas dengan biaya yang sama, jadi yang diunduh langsung 21 varian (kolom "Kalau ada waktu"). Filter ke 12 varian MVP bisa dilakukan di SQL atau saat forecasting kalau perlu.

## Minggu 1 — Data

- [x] Buat virtual env, install `requirements.txt`, salin `.env.example` jadi `.env`
- [x] `git init`, buat repo GitHub publik, commit pertama
- [x] Buka PIHPS, cek komoditas, kota, dan jenis pasar yang tersedia → perbarui tabel cakupan di atas
- [x] Unduh **satu** file contoh → simpan di `data/raw/` → catat di `data/raw/CATATAN_UNDUHAN.md`
- [x] Periksa format file contoh (kolom, baris judul, format tanggal, format angka, sel kosong) → hasil di `docs/SUMBER-DATA.md`
- [x] Implementasikan `read_pihps_file()` di `src/ingest.py` sampai file contoh lolos `validate()`
- [x] Unduh sisa file sesuai cakupan, lalu jalankan `python -m src.ingest`
  - 50 file JSON lewat `python -m src.download` → 262.810 baris, 7.755 harga kosong (3,0%), 3 Jan 2022 – 1 Des 2026. Detail di `data/raw/CATATAN_UNDUHAN.md`

**Selesai kalau:** `data/processed/food_prices.csv` ada dan lolos validasi.

## Minggu 2 — SQL

- [x] Buat database di Neon, isi `DATABASE_URL` di `.env`
  - Project `harga-pangan-jabodetabek`, region Singapura (`aws-ap-southeast-1`, paling dekat ke Indonesia), PostgreSQL 18, database `harga_pangan`, paket gratis (batas 1 GB). Koneksi direct, bukan pooler
- [x] Jalankan `python -m src.load_db` (skema + muat staging + transformasi ke star schema)
  - ±80 detik. Staging 262.810 baris → `fact_daily_price` 255.055 baris (harga kosong tidak masuk fakta). 21 komoditas, 5 kota, 2 jenis pasar, ukuran database 64 MB
  - Dicek: jumlah baris dan total harga staging (tanpa NULL) = fakta. Dijalankan dua kali, hasil tetap sama (aman diulang)
- [x] Jalankan `sql/03_quality_checks.sql`, catat temuan (tanggal kosong, lonjakan aneh, duplikat) → `docs/KUALITAS-DATA.md`
  - Duplikat 0. Satu salah input pasti (beras Bogor 4 Apr 2022), satu anomali kecil terkonfirmasi (Jakarta Pusat 10 Jan 2022). Lonjakan lain adalah kejadian nyata: minyak goreng Maret 2022, cabai Okt 2023 dan Jun 2025. Harga pasar modern jarang diperbarui. Usulan penanganan ada di dokumen itu
  - Kandidat anomali yang terlihat saat cek PIHPS: 10 Jan 2022, Kota Jakarta Pusat, pasar tradisional. Semua varian beras turun ~7–9% lalu kembali normal keesokan harinya, sementara daging ayam naik ke 44.500 dari 39.750
  - Kandidat dari profil `food_prices.csv`: Beras Kualitas Super II, Kota Bogor, tradisional, 4 Apr 2022 = 45.250 (median 16.000, harga tertinggi berikutnya 18.900). Kemungkinan salah input di sumber
  - Tanggal kosong tidak konsisten antar-tahun dan antar-jenis pasar (lihat "Hari libur nasional" di `docs/SUMBER-DATA.md`). Pasar modern Kota Bekasi kosong 8%
- [x] Jawab pertanyaan di `sql/04_analysis.sql` (tulis sendiri dengan bantuan Claude Code)
  - Q2–Q6 ditulis Claude Code atas permintaan Faiz; setiap query punya komentar metode dan satu kalimat jawaban.
  - Keputusan metode: Q2 memakai rasio terhadap moving average 2x12, bukan rata-rata tahunan, karena metode rata-rata tahunan tertipu tren (lihat komentar di query). Q3 membandingkan kenaikan menjelang Lebaran/Natal dengan perubahan 4 mingguan biasa. Q4 membandingkan selisih tradisional vs modern saat harga turun/normal/naik (kuintil per komoditas). Q5 membandingkan kota di hari yang sama (harga relatif terhadap rata-rata 5 kota), bukan median mentah. Q6 memakai window frame RANGE berbasis tanggal (bukan LAG) untuk "30 hari lalu"
- [x] Tulis 3–5 temuan utama dalam kalimat biasa di bagian bawah `sql/04_analysis.sql`
  - 5 temuan, ditulis Claude Code atas permintaan Faiz, masing-masing berisi angka + artinya untuk usaha katering. Semua angka dicek ulang otomatis terhadap hasil query (18 cek). Sebelum masuk README di Minggu 4, tulis ulang dengan kata-kata sendiri

**Selesai kalau:** setiap pertanyaan analisis punya query yang jalan dan satu kalimat jawaban.

## Minggu 3 — Dashboard

- [x] Buat view/tabel ringkas untuk dashboard (lihat `dashboard/README.md`)
  - `v_daily_price` (dasar, menyaring `dq_exclusions`) + 4 view ringkasan di `05`. `load_db` sekarang ikut menjalankan `05` dan `ANALYZE`
  - `04_analysis.sql` dipindah ke `v_daily_price`/`ref_event`. Uji regresi: Q2, Q3, Q5, Q6 identik; Q1 berubah karena outlier tersaring; Q4 diperbaiki (pivot tanpa join, 20 detik → 1 detik; peringkat tengah menggantikan NTILE yang acak untuk nilai kembar)
  - User baca-saja `looker_reader` untuk Looker Studio, sertifikat SSL di `dashboard/certs/`
- [x] Hubungkan Looker Studio ke data (langsung ke PostgreSQL atau lewat Google Sheets)
  - Opsi A, langsung ke Neon (Looker Studio sekarang bernama Data Studio). 5 data source dengan user `looker_reader`; password dimasukkan Faiz sekali, data source lain disalin dari yang pertama
- [x] Halaman 1: ringkasan (harga terkini, perubahan 30 hari, komoditas paling fluktuatif)
- [x] Halaman 2: tren dan pola musiman per komoditas, dengan filter wilayah dan jenis pasar
  - Detail isi dan pengecekan angka di `dashboard/README.md`. Halaman 1 dan 2 disusun Claude Code lewat Chrome atas permintaan Faiz
- [ ] Minta satu orang awam mencoba dashboard. Perbaiki bagian yang membuatnya bingung
  - Belum: butuh orang sungguhan. Tautan: https://datastudio.google.com/reporting/4c19decc-894d-482c-9d4b-63d30e3733ec

**Selesai kalau:** dashboard bisa dibuka lewat tautan publik.

## Minggu 4 — Forecasting dan publikasi

- [x] Pilih 1–2 deret waktu (misalnya cabai merah, pasar tradisional, DKI Jakarta)
  - Cabai Merah Keriting (paling bergejolak) dan Beras Kualitas Medium I (stabil, ada tren), keduanya Kota Jakarta Pusat, pasar tradisional. Data dibuat mingguan (rata-rata Sabtu–Jumat) karena data harian bolong di hari libur; minggu terakhir yang datanya < 3 hari dibuang. 256 minggu, 1 minggu diinterpolasi
- [x] Sisihkan 8 minggu terakhir sebagai data uji
  - Ditambah backtest *rolling-origin* 52 titik awal × horizon 1–4 minggu, karena satu jendela 8 minggu terlalu sedikit untuk menyimpulkan model mana yang lebih baik (terbukti: lihat di bawah)
- [x] Baseline: naive (harga besok = harga hari ini) dan seasonal naive
- [x] Model: ETS atau SARIMA (`statsmodels`). Bandingkan MAE dan MAPE dengan baseline secara jujur
  - ETS (tren teredam, skala log) dan ARIMA + suku Fourier (pengganti SARIMA musim 52 minggu yang terlalu berat; orde dipilih dengan AIC dari data sebelum periode backtest). Kode: `src/forecast.py`, jalankan `python -m src.forecast`
  - Hasil jujur: **naive terbaik atau seri** di backtest untuk kedua deret. Cabai: MAPE naive 13,0%, ETS 13,0% (α = 1 → sama dengan naive), ARIMA + Fourier 14,4%, seasonal naive 24,5%. Di uji 8 minggu seasonal naive menang (7,6%), tapi di backtest hanya mengalahkan naive di 16 dari 52 titik → kebetulan
- [x] Simpan grafik hasil di `reports/figures/`
  - `forecast_next4w_<deret>.png` (fan chart prediksi 4 minggu + rentang 50%/80% dari kesalahan backtest) dan `evaluation_<deret>.png` (uji 8 minggu vs backtest). Metrik, prediksi, dan rentangnya dalam CSV di `reports/`
- [x] Tulis ulang `README.md`: masalah → data → pendekatan → temuan → keterbatasan → tautan dashboard
  - Ditulis Claude Code atas permintaan Faiz. Sebelum interview, latih menjelaskan temuan dan hasil forecasting dengan kata-kata sendiri
- [x] Pertimbangkan README versi bahasa Inggris untuk recruiter
  - `README.en.md`, ditautkan dari `README.md`
- [ ] Tambahkan proyek ke website portofolio
  - Belum: alamat dan teknologi website Faiz belum diketahui. Teks deskripsi proyek siap tempel ada di `docs/PORTOFOLIO.md`
- Halaman 3 dashboard (prediksi) tidak dibuat: opsional, dan hasil prediksi sudah ada di README dan `reports/`

**Selesai kalau:** repo GitHub publik berisi README final, dan dashboard bisa dibuka dari tautan di README.

## Tambahan — Perbaikan visual (3 Des 2026)

Masukan Faiz: visualisasi terasa jelek, tidak interaktif, dan datar. Diagnosis: grafik README memakai gaya bawaan matplotlib dengan judul yang hanya menamai grafik; dashboard Data Studio memakai tema bawaan tanpa angka utama atau sorotan.

- [x] Desain ulang grafik README: judul berupa kesimpulan, fan chart prediksi dengan rentang dari kesalahan backtest, grafik "uji 8 minggu vs backtest". Gaya bersama di `src/style.py`
- [x] Halaman web interaktif dengan Plotly: `python -m src.build_site` → `site/index.html` (hero dengan 4 angka utama, 9 grafik interaktif, versi HP dicek)
- [x] Aktifkan GitHub Pages (Source = GitHub Actions, lewat `gh api`). Live: https://batakers.github.io/harga-pangan-jabodetabek/ (dicek 3 Des 2026: 9 grafik tampil, tanpa error console). Catatan: run pertama gagal karena workflow jalan sebelum Pages aktif; run ulang berhasil
- [x] Percantik dashboard Data Studio dengan gaya yang sama (3 Des 2026): tema (latar, kartu, font, palet), header gelap di tiap halaman, 8 kartu angka (4 di halaman 1, 4 yang mengikuti komoditas di halaman 2), warna naik/turun oranye/biru, judul berupa temuan, dan halaman 3 baru "Kota & pasar" dari view `v_market_gap` dan `v_city_gap` (metode Q4/Q5; halaman web sekarang membaca view yang sama). Detail: `dashboard/README.md`
- [x] Kritik dashboard Data Studio dengan skill dashboard-design, lalu perbaiki 8 temuannya (3 Des 2026): kartu Lebaran/Natal pakai median + "naik X dari N tahun · rentang" (view baru `v_event_summary`), satu definisi CV di semua tempat (per kota, 22–31%), kartu CV dengan "peringkat 1 dari 21" dan pil "Data per …" (view baru `v_commodity_summary`), warna hanya untuk perubahan ≥ ±5%, kontrol dipindah ke atas kartu, judul jadi nama singkat tanpa angka, paragraf catatan diganti tautan Metode ↗ ke halaman web, dan format angka tabel disamakan dengan kartu. Detail dan keterbatasan: `dashboard/README.md`
- [x] Redesign halaman web GitHub Pages (4 Des 2026), susunan "cerita per bab" pilihan Faiz: header ringkas dengan pil "Data per …" dan 4 kartu temuan yang bisa diklik, daftar isi menempel dengan sorotan bab aktif, teks pengantar 1–2 kalimat (catatan panjang di bagian "Catatan"), bab baru "08 Cara dibuat" (alur pipeline + skill + tautan file), dan angka yang sama dengan dashboard (median Lebaran/Natal dan CV dari `v_event_summary`/`v_commodity_summary`, warna hanya untuk ≥ ±5%). Template dipindah ke `src/site_template.html`. Dicek di 1440/768/375 px. Review akhir (reviewer terpisah) menemukan dan sudah diperbaiki: `python -m src.load_db` gagal sejak commit sebelumnya karena urutan DROP view, pembulatan ganda CV/median di view (2,47 → 2,5 → "3%"), halaman kosong di HP kalau CDN Plotly gagal, dan kontras tombol
- [x] Kritik halaman web baru dengan skill dashboard-design, lalu perbaiki 12 temuannya (4 Des 2026): klaim teks (judul bab, catatan) diperiksa otomatis terhadap data saat build; tanggal titik awal prediksi ditulis (tidak ada dua "sekarang"); biru/oranye hanya untuk arah harga (sorotan CV abu-abu tua, grafik model hanya naive yang berwarna); legenda CV per warna; bab 01 menampilkan 8 perubahan terbesar + tombol "Tampilkan semua"; grafik digambar setelah teks dengan status "Memuat grafik…"/"Grafik tidak bisa dimuat"; daftar isi HP jadi bar ringkas + kisi menu; Metode tersorot di dasar halaman; label pembaca layar berisi temuan. Dashboard Data Studio ikut disamakan: sorotan CV ≥ 20% abu-abu tua `#3d4b5c` dengan label putih
- [x] Rapikan repo sebelum dibagikan (4 Des 2026): dashboard dicek bisa dibuka tanpa login Google (profil browser baru, data tampil); ringkasan "Temuan utama" di `sql/04_analysis.sql` memakai CV per kota yang sama dengan README (cabai 22–31%, beras 2–4%); README menjelaskan 255.055 harga terisi vs 255.054 yang dianalisis (1 salah input dikeluarkan); dokumen kerja agen AI (`docs/superpowers/`) dikeluarkan dari repo, tetap ada di komputer lokal
