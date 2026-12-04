# Harga Pangan Jabodetabek: Dashboard & Prediksi

Analisis harga harian 21 bahan pokok di 5 kota Jabodetabek (Jan 2022 – Des 2026) untuk usaha kuliner dan katering: komoditas mana yang paling berisiko, kapan harga biasanya naik, di mana belanja lebih murah, dan seberapa jauh harga bisa diprediksi.

**Halaman interaktif:** https://batakers.github.io/harga-pangan-jabodetabek/ · **Dashboard:** https://datastudio.google.com/reporting/4c19decc-894d-482c-9d4b-63d30e3733ec · *English version: [README.en.md](README.en.md)*

Alat: Python (pandas, statsmodels, Plotly), PostgreSQL (Neon), SQL, Data Studio (Looker Studio).

## Masalah

Usaha kuliner dan katering sangat terpengaruh naik-turunnya harga bahan pokok seperti cabai, bawang, beras, dan telur. Proyek ini menjawab tiga pertanyaan:

1. Komoditas mana yang harganya paling tidak stabil?
2. Kapan harga biasanya naik (pola musiman, Ramadan/Lebaran, akhir tahun)?
3. Berapa perkiraan harga 2–4 minggu ke depan, dan seberapa akurat dibanding cara paling sederhana (baseline)?

## Data

- **Sumber:** Pusat Informasi Harga Pangan Strategis (PIHPS) Nasional, Bank Indonesia — https://www.bi.go.id/hargapangan
- **Cakupan:** harga harian (hari kerja) 3 Jan 2022 – 1 Des 2026; 21 varian dari 10 kelompok komoditas; pasar tradisional dan pasar modern; Kota Jakarta Pusat, Bogor, Depok, Bekasi, Tangerang (hanya 5 kota ini yang tersedia di PIHPS untuk Jabodetabek).
- **Ukuran:** 50 file (2 jenis pasar × 5 kota × 5 tahun), 262.810 baris, 255.055 harga terisi. Satu salah input dikeluarkan, jadi analisis, dashboard, dan halaman web memakai 255.054 harga.
- Cara mengambil data: [`docs/SUMBER-DATA.md`](docs/SUMBER-DATA.md). Hasil cek kualitas data: [`docs/KUALITAS-DATA.md`](docs/KUALITAS-DATA.md).

## Pendekatan

```
PIHPS  ->  src/download.py  ->  data/raw/*.json  ->  src/ingest.py  ->  data/processed/food_prices.csv
                                                                                 |
                                                                           src/load_db.py
                                                                                 v
            PostgreSQL (Neon): staging -> star schema -> v_daily_price (data salah input disaring)
                                                 |
                     +---------------------------+----------------------------+
                     v                           v                            v
          sql/04_analysis.sql         sql/05_dashboard_views.sql      src/forecast.py
          (6 pertanyaan analisis)     -> Data Studio (3 halaman)      (prediksi 1-4 minggu)
```

Keputusan penting:

- **Pengambilan data yang bisa diulang.** Data diambil dari endpoint JSON yang dipakai halaman PIHPS, per kota × jenis pasar × tahun, dengan jeda 10 detik. Hasilnya dicocokkan dengan file Excel dari tombol Download: 5.460 baris identik.
- **Star schema di PostgreSQL** (`fact_daily_price` + dimensi komoditas, wilayah, jenis pasar). Satu view bersih, `v_daily_price`, menjadi sumber untuk analisis maupun dashboard. Data yang salah input dicatat di tabel `dq_exclusions` lengkap dengan alasannya, bukan dihapus.
- **Analisis yang tahan jebakan.** Beberapa keputusan metode di [`sql/04_analysis.sql`](sql/04_analysis.sql):
  - Pola musiman dihitung terhadap moving average 12 bulan, bukan rata-rata tahunan, karena metode rata-rata tahunan tertipu tren kenaikan harga beras.
  - Kota dibandingkan **di hari yang sama**. Median harga mentah memberi jawaban berbeda untuk 9 dari 21 komoditas.
  - Kenaikan menjelang Lebaran dibandingkan dengan perubahan 4 mingguan biasa, bukan dengan nol.
- **Forecasting dengan evaluasi jujur.** Data mingguan diuji dengan dua cara: data uji 8 minggu terakhir, dan backtest *rolling-origin* (52 titik awal × prediksi 1–4 minggu). Orde ARIMA dipilih hanya dari data sebelum periode backtest, supaya tidak ada kebocoran data. Rentang prediksi diambil dari kesalahan nyata di backtest (kuantil 10–90%), bukan dari asumsi distribusi normal.
- **Tiga lapis visualisasi untuk tiga kebutuhan.**
  - **Dashboard Data Studio** untuk eksplorasi dengan filter.
  - **Halaman web Plotly** ([`src/build_site.py`](src/build_site.py)) untuk menceritakan temuan secara interaktif. Halamannya berupa file statis di GitHub Pages: gratis, tanpa server, tanpa kredensial database di tempat publik.
  - **Grafik statis** di README ini. Judulnya berupa kesimpulan, bukan nama grafik.
  - Ketiganya memakai warna dan format angka yang sama ([`src/style.py`](src/style.py)).

## Temuan

1. **Cabai adalah risiko biaya terbesar.** Dalam setahun, harga cabai di satu kota bergeser rata-rata 22–31% dari rata-ratanya (koefisien variasi, dihitung per kota lalu dirata-ratakan, sama dengan dashboard dan halaman web). Bawang merah 21%, beras hanya 2–4%, dan daging sapi 2–3%. Dalam 30 hari, cabai rawit merah pernah naik **176%** (9 Des 2024 → 8 Jan 2025).
2. **Cabai dan bawang merah punya musim; bahan lain hampir tidak.**
   - Keduanya biasanya mahal di Januari–April dan murah di September–Oktober. Contohnya cabai rawit merah: di bulan Maret sekitar 39% di atas tren, di September 23% di bawahnya.
   - Pola bawang merah (puncak April, lembah September) muncul di 4 dari 4 tahun.
   - Beras, gula, daging, dan minyak goreng kemasan hanya bergeser 2–5 poin sepanjang tahun.
3. **Lebaran menaikkan harga protein hewani, sedikit tapi konsisten.**
   - Dalam 4 minggu menjelang Lebaran: daging sapi +3,2%, daging ayam +4,0%, telur +2,1%. Ketiganya naik di 5 dari 5 tahun, sedangkan perubahan 4 mingguan biasanya sekitar 0%.
   - Menjelang Natal, telur naik +6,4% (4 dari 4 tahun).
   - Beras dan gula praktis tidak terpengaruh.
4. **Tempat belanja menentukan biaya.**
   - Dibanding pasar tradisional, pasar modern 50–74% lebih mahal untuk cabai dan bawang merah, dan 16–29% untuk daging dan bawang putih. Sebaliknya, pasar modern 1–10% lebih murah untuk beras dan gula.
   - Harga di pasar modern bereaksi lambat. Saat harga cabai di pasar tradisional naik 47% dalam sebulan, di pasar modern hanya naik 14%, lalu menyusul sebulan kemudian.
5. **Lokasi juga berpengaruh.**
   - Kota Jakarta Pusat termahal untuk 13 dari 21 komoditas.
   - Kota Bogor termurah untuk cabai dan bawang merah, konsisten 5 dari 5 tahun. Untuk cabai merah besar, harga di Bogor sekitar 20% di bawah rata-rata 5 kota.
6. **Harga 2–4 minggu ke depan paling baik ditebak dengan harga minggu ini.** Rinciannya di bagian berikut.

### Prediksi harga

Dua deret diuji, keduanya di Kota Jakarta Pusat, pasar tradisional, data mingguan:
- **Cabai merah keriting**: paling bergejolak.
- **Beras medium I**: stabil dengan tren naik.

Empat model dibandingkan:
- **Naive**: harga minggu depan sama dengan minggu ini.
- **Seasonal naive**: sama dengan harga 52 minggu lalu.
- **ETS**: exponential smoothing dengan tren teredam.
- **ARIMA + suku Fourier**: bentuk SARIMA untuk musim 52 minggu.

Kode: [`src/forecast.py`](src/forecast.py).

| MAPE (persen) | Cabai: backtest 52 titik, 1–4 minggu | Cabai: uji 8 minggu | Beras: backtest | Beras: uji 8 minggu |
|---|---|---|---|---|
| **Naive** | **13,0** | 14,2 | **0,13** | **0,00** |
| ETS | 13,0 | 14,2 | 0,19 | 0,17 |
| ARIMA + Fourier | 14,4 | 11,8 | 0,32 | 0,30 |
| Seasonal naive | 24,5 | **7,6** | 4,37 | 2,64 |

**Model yang lebih rumit tidak mengalahkan baseline naive.** Ini hasilnya, apa adanya:

- **Cabai.**
  - ETS "belajar" bahwa tebakan terbaik adalah harga terakhir (α = 1, tren ≈ 0), sehingga hasilnya sama dengan naive.
  - Pola musiman (ARIMA + Fourier) justru menambah kesalahan, sekitar 11% lebih besar dari naive.
  - Rata-rata kesalahan naive membesar seiring horizon: sekitar Rp3.900/kg (7%) untuk 1 minggu, Rp6.500/kg (12%) untuk 2 minggu, dan Rp9.200/kg (17%) untuk 4 minggu.
- **Uji 8 minggu menyesatkan kalau berdiri sendiri.** Di sana seasonal naive menang telak (7,6%). Tapi dalam backtest setahun, seasonal naive paling buruk dan hanya lebih akurat dari naive di 16 dari 52 titik awal. Satu jendela 8 minggu hanyalah satu sampel masa depan.
- **Beras.** Harganya berubah bertahap dan jarang, jadi harga minggu ini meleset kurang dari 0,2%.
- **Artinya untuk usaha katering:** pakai harga minggu ini sebagai titik tengah.
  - Untuk cabai, rata-rata kesalahannya 12–17%, tapi sesekali jauh lebih besar.
  - Supaya anggaran cukup di 9 dari 10 kasus, siapkan cadangan sekitar **+23% untuk 2 minggu** dan **+34% untuk 4 minggu**, terutama menjelang akhir dan awal tahun (temuan 2).
  - Angka ini adalah batas atas rentang 80% di grafik pertama. Rentang itu diambil dari 52 kesalahan nyata di backtest, jadi sifatnya perkiraan kasar.

![Cabai merah keriting 4 minggu ke depan: prediksi dengan rentang kesalahan](reports/figures/forecast_next4w_cabai_merah_keriting.png)

![Satu jendela uji bisa menipu: uji 8 minggu vs backtest 52 minggu](reports/figures/evaluation_cabai_merah_keriting.png)

Grafik yang sama untuk beras, prediksi 4 minggu ke depan dengan rentangnya, dan semua metrik ada di [`reports/`](reports/).

## Halaman interaktif dan dashboard

**Halaman interaktif:** https://batakers.github.io/harga-pangan-jabodetabek/

Semua temuan di atas dalam satu halaman. Grafiknya bisa di-hover, dan ada beberapa kontrol:
- dropdown komoditas untuk tren mingguan, dengan range slider
- tombol Lebaran/Natal
- dropdown deret untuk prediksi

Halaman dibuat oleh `python -m src.build_site` dari database yang sama. Datanya snapshot, jadi build ulang setelah data diperbarui.

**Dashboard Data Studio:** https://datastudio.google.com/reporting/4c19decc-894d-482c-9d4b-63d30e3733ec

![Halaman Ringkasan dashboard Data Studio](reports/figures/dashboard_ringkasan.jpg)

- **Ringkasan**: kartu harga terakhir untuk cabai rawit merah, cabai merah keriting, bawang merah, dan beras medium I, tabel perubahan 30 hari per komoditas, dan 10 komoditas paling tidak stabil. Filter: jenis pasar, kota, kelompok komoditas.
- **Tren & musim**: kartu untuk komoditas yang dipilih (harga terakhir, variasi harga setahun beserta peringkatnya, median perubahan menjelang Lebaran dan Natal beserta "naik X dari N tahun"), tren mingguan dengan penanda 28 hari menjelang Lebaran/Natal, pola musiman, dan tabel per tahun. Filter: komoditas, jenis pasar, kota.
- **Kota & pasar**: selisih harga pasar modern vs tradisional per komoditas, dan heatmap selisih tiap kota dari rata-rata 5 kota.

Gayanya sama dengan grafik README dan halaman web: oranye = naik atau lebih mahal, biru = turun atau lebih murah, dan warna hanya muncul kalau perubahannya minimal ±5%. Judul grafik berupa nama singkat; penjelasan metode ada di halaman web lewat tautan **Metode ↗** di header.

Detail sumber data dan cara membangunnya: [`dashboard/README.md`](dashboard/README.md).

## Keterbatasan

- **Cakupan wilayah:** hanya 5 kota. DKI Jakarta diwakili Kota Jakarta Pusat, dan kabupaten di Bodetabek tidak tersedia di PIHPS.
- **Jenis harga:** rata-rata pasar sampel PIHPS, bukan harga grosir atau harga beli sebenarnya oleh usaha katering. Harga pasar modern jarang diperbarui, sehingga bergerak seperti tangga.
- **Data kosong:**
  - Ada tanggal kosong, terutama hari libur 2022.
  - Beras bawah di pasar modern Kota Bekasi kosong selama 1,5 tahun.
  - Satu salah input dikeluarkan dari analisis. Detailnya di [`docs/KUALITAS-DATA.md`](docs/KUALITAS-DATA.md).
- **Prediksi:**
  - Hanya 2 deret dan hanya memakai riwayat harga.
  - Faktor penyebab lonjakan cabai, seperti cuaca, panen, dan distribusi, tidak dimasukkan. Model yang memakai data itu adalah langkah lanjutan yang masuk akal.
- **Sumber data:** endpoint JSON PIHPS tidak terdokumentasi resmi, jadi bisa berubah sewaktu-waktu. Unduhan manual lewat tombol Download tetap didukung `src/ingest.py`.

## Cara menjalankan (Windows, PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # lalu isi DATABASE_URL

python -m src.download      # PIHPS -> data/raw/*.json (±1 jam, 50 file)
python -m src.ingest        # data/raw/ -> data/processed/food_prices.csv
python -m src.load_db       # CSV -> PostgreSQL: skema, star schema, view dashboard
python -m src.forecast      # prediksi + metrik + grafik -> reports/
python -m src.build_site    # halaman web interaktif -> site/index.html
```

Halaman `site/` di-deploy ke GitHub Pages oleh [`.github/workflows/pages.yml`](.github/workflows/pages.yml) setiap kali folder itu berubah di branch `main`.

Query analisis (`sql/03_quality_checks.sql`, `sql/04_analysis.sql`) dijalankan di SQL Editor Neon atau klien PostgreSQL mana pun.

## Struktur folder

```
.
├── README.md / README.en.md
├── requirements.txt
├── .env.example         contoh konfigurasi (salin jadi .env)
├── docs/                rencana kerja, cara mengambil data, hasil cek kualitas
├── data/                raw (asli, tidak diedit), interim, processed — tidak di-commit
├── sql/                 01 skema, 02 transformasi, 03 cek kualitas, 04 analisis, 05 view dashboard
├── src/                 download, ingest, load_db, forecast, build_site, style (gaya grafik bersama)
├── dashboard/           catatan Data Studio + sertifikat SSL publik untuk koneksi ke Neon
├── reports/             metrik dan prediksi (CSV), figures/ grafik
├── site/                halaman web interaktif (hasil build_site, di-deploy ke GitHub Pages)
└── .github/workflows/   deploy GitHub Pages
```

## Sumber data

Data harga: Bank Indonesia, Pusat Informasi Harga Pangan Strategis (PIHPS) Nasional.
