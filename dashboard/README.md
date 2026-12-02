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

## Rancangan halaman

**Halaman 1 — Ringkasan**
- Filter: jenis pasar (`market_label`, default Pasar tradisional), kota, kelompok komoditas
- Kartu angka: tanggal data terakhir
- Tabel: harga terakhir per komoditas dan perubahan 30 hari (%)
- Grafik batang: komoditas paling tidak stabil (rata-rata CV), dengan filter tahun

**Halaman 2 — Tren dan pola musiman**
- Filter: komoditas (satu pilihan), jenis pasar, kota
- Grafik garis harga harian, dengan periode 28 hari menjelang Lebaran/Natal ditandai
- Grafik batang indeks musiman per bulan (garis acuan 100)
- Tabel perubahan harga menjelang Lebaran dan Natal per tahun

**Halaman 3 (opsional) — Prediksi**
- Harga aktual vs prediksi untuk 8 minggu data uji, ditambah prediksi ke depan

Di setiap halaman, cantumkan sumber: "Data: Bank Indonesia – PIHPS Nasional".

## Tautan

- Dashboard: _(isi setelah dipublikasikan)_
