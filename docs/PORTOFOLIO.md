# Teks untuk website portofolio

Siap tempel. Pilih versi pendek untuk kartu proyek, versi panjang untuk halaman detail. Sesuaikan gaya bahasanya dengan bagian lain di website.

- Repo: https://github.com/batakers/harga-pangan-jabodetabek
- Halaman interaktif (tautan utama untuk pengunjung): https://batakers.github.io/harga-pangan-jabodetabek/
- Dashboard: https://datastudio.google.com/reporting/4c19decc-894d-482c-9d4b-63d30e3733ec
- Gambar sampul yang disarankan: tangkapan layar bagian atas halaman interaktif (hero gelap + 4 angka utama), atau `reports/figures/forecast_next4w_cabai_merah_keriting.png`
- Tag: Python · pandas · SQL · PostgreSQL · Plotly · Data Studio · statsmodels · Forecasting

## Bahasa Indonesia

**Judul:** Harga Pangan Jabodetabek: Dashboard & Prediksi

**Pendek (kartu, ±40 kata):**
Analisis 255 ribu harga harian 21 bahan pokok di 5 kota Jabodetabek (2022–2026) dari data Bank Indonesia. Pipeline Python → PostgreSQL, analisis SQL, dashboard interaktif, dan uji forecasting yang jujur: model sederhana ternyata mengalahkan ETS dan ARIMA.

**Panjang (halaman detail):**
Usaha katering sangat terpengaruh naik-turunnya harga cabai, bawang, dan beras. Saya mengumpulkan 262 ribu baris harga harian dari PIHPS Bank Indonesia lewat script yang bisa diulang, memuatnya ke star schema di PostgreSQL, lalu menjawab enam pertanyaan bisnis dengan SQL (window function, moving average 2x12, perbandingan di hari yang sama).

Temuan utama:
- Cabai adalah risiko biaya terbesar: harganya bergeser rata-rata 22–31% dalam setahun dan pernah naik 176% dalam 30 hari.
- Menjelang Lebaran, harga daging dan telur naik sedikit tapi konsisten 5 dari 5 tahun.
- Pasar modern 50–74% lebih mahal untuk cabai, tapi lebih murah untuk beras.

Untuk prediksi, saya membandingkan naive, seasonal naive, ETS, dan ARIMA + Fourier dengan backtest 52 titik. Hasilnya: tidak ada model yang mengalahkan baseline naive. Uji 8 minggu biasa justru menunjuk pemenang yang salah. Hasil ini saya tulis apa adanya.

## English

**Title:** Jabodetabek Food Prices: Dashboard & Forecasting

**Short (card, ~40 words):**
Analysis of 255k daily prices for 21 staple foods across 5 Greater Jakarta cities (2022–2026), using Bank Indonesia data. A Python → PostgreSQL pipeline, SQL analysis, an interactive dashboard, and an honest forecasting test: the simple baseline beat ETS and ARIMA.

**Long (detail page):**
Caterers are exposed to swings in the price of chili, shallots and rice. I collected 262k rows of daily prices from Bank Indonesia's PIHPS with a reproducible script, loaded them into a PostgreSQL star schema, and answered six business questions in SQL (window functions, a 2x12 moving average, same-day comparisons).

Key findings:
- Chili is the largest cost risk: its price varies by 22–31% within a year and once rose 176% in 30 days.
- Before Eid al-Fitr, meat and egg prices rise slightly but consistently, in 5 of 5 years.
- Modern markets are 50–74% more expensive for chili, but cheaper for rice.

For forecasting, I compared naive, seasonal naive, ETS and ARIMA + Fourier with a 52-origin backtest. None of the models beat the naive baseline, and a single 8-week holdout pointed to the wrong winner. I report this result as it is.
