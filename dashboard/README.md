# Dashboard (Looker Studio)

## Untuk siapa

Pemilik usaha kuliner atau katering di Jabodetabek yang ingin tahu kapan harga bahan pokok biasanya naik, supaya bisa mengatur stok dan harga jual.

## Rancangan halaman

**Halaman 1 — Ringkasan**
- Kartu angka: harga terakhir per komoditas dan perubahan 30 hari (%)
- Tabel: komoditas paling tidak stabil (CV dari `sql/04_analysis.sql` Q1)
- Filter: jenis pasar, kota

**Halaman 2 — Tren dan pola musiman**
- Grafik garis harga harian, dengan filter komoditas, kota, jenis pasar
- Grafik batang indeks musiman per bulan (dari Q2)
- Tandai periode Ramadan/Lebaran dan akhir tahun

**Halaman 3 (opsional) — Prediksi**
- Harga aktual vs prediksi untuk 8 minggu data uji, ditambah prediksi ke depan

Di setiap halaman, cantumkan sumber: "Data: Bank Indonesia – PIHPS Nasional".

## Sumber data dashboard

Pakai view `v_daily_price` dari `sql/05_dashboard_views.sql`, ditambah view ringkasan yang dibuat di Minggu 3.

## Cara menghubungkan

- **Opsi A — langsung ke PostgreSQL:** Looker Studio punya konektor PostgreSQL. Database Neon memerlukan koneksi SSL, jadi cek panduan koneksi terbaru sebelum mencoba.
- **Opsi B — lewat Google Sheets:** ekspor view ke CSV, unggah ke Google Sheets, lalu hubungkan Sheets ke Looker Studio. Paling mudah, tapi pembaruan data harus manual.

Mulai dengan Opsi B kalau Opsi A memakan waktu lebih dari satu jam.

## Tautan

- Dashboard: _(isi setelah dipublikasikan)_
