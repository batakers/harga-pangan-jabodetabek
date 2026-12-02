# Dashboard (Looker Studio)

## Untuk siapa

Pemilik usaha kuliner atau katering di Jabodetabek yang ingin tahu kapan harga bahan pokok biasanya naik, supaya bisa mengatur stok dan harga jual.

## Sumber data

Semua view ada di database Neon dan dibuat ulang otomatis oleh `python -m src.load_db`. Data yang tercatat di `dq_exclusions` (salah input di sumber) sudah disaring di `v_daily_price`, jadi tidak ikut ke dashboard.

| View | File | Dipakai di | Isi (satu baris = ...) |
|---|---|---|---|
| `v_daily_price` | `sql/02_transform.sql` | Halaman 2: grafik tren | harga per tanggal x komoditas x kota x jenis pasar, plus penanda `event_window` (28 hari menjelang Lebaran/Natal) |
| `v_latest_price` | `sql/05_dashboard_views.sql` | Halaman 1: harga terkini | harga terakhir dan harga sekitar 30 hari sebelumnya, per komoditas x kota x jenis pasar |
| `v_volatility_yearly` | `sql/05_dashboard_views.sql` | Halaman 1: paling tidak stabil | CV harga per komoditas x kota x jenis pasar x tahun |
| `v_seasonal_index` | `sql/05_dashboard_views.sql` | Halaman 2: pola musiman | indeks musiman (rata-rata 100) per komoditas x kota x jenis pasar x bulan |
| `v_event_effect` | `sql/05_dashboard_views.sql` | Halaman 2: Lebaran dan Natal | perubahan harga 28 hari menjelang acara per komoditas x kota x jenis pasar x tahun |

Kolom filter punya nama yang sama di semua view (`commodity`, `commodity_group`, `city`, `market_label`), supaya satu kontrol filter di Looker Studio berlaku untuk semua grafik di halaman itu.

Semua view dihitung per kota. Kalau tidak ada filter kota, Looker Studio harus **merata-ratakan** kelima kota: set agregasi metrik ke **Average**, bukan Sum. Untuk perubahan harga di `v_latest_price`, pakai field terhitung `SUM(latest_price) / SUM(prev_price) - 1` supaya hasilnya perubahan harga rata-rata 5 kota, bukan rata-rata dari 5 persentase.

## Cara menghubungkan (Opsi A: langsung ke PostgreSQL)

Mengikuti panduan resmi Neon ([Connect Looker Studio to Neon](https://neon.com/docs/connect/connect-looker-studio), dicek 3 Des 2026). Satu data source per view.

1. Looker Studio → **Create** → **Data source** → konektor **PostgreSQL**.
2. Isi **Basic**:
   - **Host name or IP**: bagian setelah `@` di `DATABASE_URL` pada `.env`, sampai sebelum `/` (host direct, tanpa `-pooler`)
   - **Port**: kosongkan
   - **Database**: `harga_pangan`
   - **Username**: `looker_reader` (user baca-saja, lihat di bawah)
   - **Password**: `LOOKER_DB_PASSWORD` di `.env`
3. Centang **Enable SSL**. Biarkan **Enable client authentication** tidak dicentang.
4. **Server certificate**: unggah `dashboard/certs/isrgrootx1.pem`. Ini sertifikat root publik Let's Encrypt (ISRG Root X1, SHA-256 `96:BC:EC:06:...:08:C6`, berlaku sampai 2035), bukan rahasia.
5. **Authenticate**, pilih view, lalu **Connect**.

Kenapa `looker_reader`, bukan user owner: Looker Studio menyimpan password di data source. User ini hanya bisa `SELECT` (sudah diuji: `INSERT` ditolak), jadi kalau bocor, data tidak bisa diubah atau dihapus. Hak bacanya tetap ada setelah `load_db` membuat ulang view, karena Neon memberi *default privileges* untuk objek baru milik owner.

## Yang sudah dibangun (3 Des 2026)

Looker Studio sekarang bernama **Data Studio** (produk yang sama). Laporan: **Harga Pangan Jabodetabek**, dua halaman, Freeform layout 1200 x 900.

**Data source.** Lima data source PostgreSQL, satu per view, dengan user `looker_reader` dan kredensial pemilik (*owner's credentials*): penonton membaca data lewat user itu, tanpa login database. Data source 2-5 dibuat dengan *Make a copy* dari data source pertama lalu *Edit connection* ke view lain, jadi password cukup dimasukkan sekali. Agregasi bawaan semua kolom angka diset ke **Average**. Data freshness bawaan 12 jam.

**Halaman 1 — Ringkasan**
- Kontrol: Jenis pasar (`market_label`, bawaan Pasar tradisional), Kota, Kelompok komoditas. Ketiganya ikut memfilter kedua grafik walau data source-nya berbeda, karena nama kolomnya sama
- Tabel (`v_latest_price`): Komoditas, Harga terakhir (Rp/kg), Perubahan 30 hari, diurutkan dari kenaikan terbesar. Perubahan memakai field terhitung `change_30d` = `SUM(latest_price) / SUM(prev_price) - 1` (tipe Percent), supaya hasilnya perubahan harga rata-rata kota terpilih
- Grafik batang (`v_volatility_yearly`): 10 komoditas dengan rata-rata CV tertinggi, 2022–2026
- Catatan sumber dan definisi di bawah

**Halaman 2 — Tren & musim**
- Kontrol: Komoditas (satu pilihan, bawaan Cabai Rawit Merah), Jenis pasar (bawaan Pasar tradisional), Kota
- Time series (`v_daily_price`): harga rata-rata **per minggu** (tipe tanggal ISO Year Week, supaya akhir pekan tanpa data tidak membuat garis turun ke nol). Seri kedua `price_event` = `CASE WHEN event_window IS NULL THEN NULL ELSE price END`, tampil sebagai garis oranye tebal hanya di 28 hari menjelang Lebaran/Natal (Missing data: Line breaks)
- Grafik kolom (`v_seasonal_index`): selisih dari harga normal per bulan = field terhitung di grafik `AVG(seasonal_index) - 100`. Ditampilkan sebagai selisih (di atas/bawah nol), bukan indeks mentah, karena batang yang mulai dari nol membuat indeks 95–105 terlihat sama tinggi
- Tabel (`v_event_effect`): Momen, Tahun, Perubahan 28 hari (persen)
- Catatan penjelasan di bawah

**Dicek di mode tampilan:** angka cocok dengan SQL. Contoh: harga terakhir cabai rawit merah tradisional 73.660 (= rata-rata 5 kota di `v_latest_price`), indeks musiman cabai rawit merah Maret +40 dan September −22 (Q2: 139 dan 77), Natal 2025 +81,6 persen (Q3 per tahun: +81,3; dashboard merata-ratakan per kota).

**Belum ada:** kartu angka tanggal data terakhir (tanggal ditulis di catatan sumber, perlu diubah manual setelah data diperbarui); filter tahun untuk grafik CV.

**Halaman 3 (opsional, Minggu 4) — Prediksi: tidak dibuat.** Hasil prediksi (grafik 8 minggu uji, backtest, dan prediksi 4 minggu ke depan) ada di `README.md`, `reports/`, dan versi interaktifnya di halaman web (`python -m src.build_site`, https://batakers.github.io/harga-pangan-jabodetabek/#prediksi). Kalau nanti ingin ditambahkan ke dashboard: muat `reports/forecast_holdout.csv` dan `reports/forecast_next4w.csv` ke tabel di Neon, lalu buat time series aktual vs prediksi.

## Tautan

- Dashboard (Unlisted: siapa pun yang punya tautan bisa melihat, tidak muncul di pencarian): https://datastudio.google.com/reporting/4c19decc-894d-482c-9d4b-63d30e3733ec
