# Dashboard (Looker Studio)

## Untuk siapa

Pemilik usaha kuliner atau katering di Jabodetabek yang ingin tahu kapan harga bahan pokok biasanya naik, supaya bisa mengatur stok dan harga jual.

## Sumber data

Semua view ada di database Neon dan dibuat ulang otomatis oleh `python -m src.load_db`. Data yang tercatat di `dq_exclusions` (salah input di sumber) sudah disaring di `v_daily_price`, jadi tidak ikut ke dashboard.

| View | File | Dipakai di | Isi (satu baris = ...) |
|---|---|---|---|
| `v_daily_price` | `sql/02_transform.sql` | Halaman 2: grafik tren | harga per tanggal x komoditas x kota x jenis pasar, plus penanda `event_window` (28 hari menjelang Lebaran/Natal) |
| `v_latest_price` | `sql/05_dashboard_views.sql` | Halaman 1: kartu dan tabel; halaman 2: kartu harga | harga terakhir dan harga sekitar 30 hari sebelumnya, per komoditas x kota x jenis pasar |
| `v_volatility_yearly` | `sql/05_dashboard_views.sql` | Halaman 1: grafik CV | CV harga per komoditas x kota x jenis pasar x tahun |
| `v_seasonal_index` | `sql/05_dashboard_views.sql` | Halaman 2: pola musiman | indeks musiman (rata-rata 100) per komoditas x kota x jenis pasar x bulan |
| `v_event_effect` | `sql/05_dashboard_views.sql` | Halaman 2: tabel per tahun | perubahan harga 28 hari menjelang acara per komoditas x kota x jenis pasar x tahun |
| `v_commodity_summary` | `sql/05_dashboard_views.sql` | Halaman 2: kartu CV; pil "Data per …" di semua halaman | CV rata-rata 5 kota per komoditas x jenis pasar, peringkatnya dari 21, dan tanggal data terakhir |
| `v_event_summary` | `sql/05_dashboard_views.sql` | Halaman 2: kartu Lebaran/Natal | median perubahan per tahun (rata-rata 5 kota), berapa tahun naik, dan rentang min–maks, per momen x komoditas x jenis pasar |
| `v_market_gap` | `sql/05_dashboard_views.sql` | Halaman 3: pasar modern vs tradisional | median selisih harga modern / tradisional di hari dan kota yang sama, per komoditas (metode Q4) |
| `v_city_gap` | `sql/05_dashboard_views.sql` | Halaman 3: antar kota | median harga kota / rata-rata 5 kota di hari yang sama, per komoditas x kota, pasar tradisional (metode Q5) |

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

Looker Studio sekarang bernama **Data Studio** (produk yang sama). Laporan: **Harga Pangan Jabodetabek**, tiga halaman, Freeform 1200 x 1060 (halaman 3: 1300), tampilan *Fit to width*.

![Ringkasan](../reports/figures/dashboard_ringkasan.jpg)

**Data source.** Sembilan data source PostgreSQL, satu per view, dengan user `looker_reader` dan kredensial pemilik (*owner's credentials*): penonton membaca data lewat user itu, tanpa login database. Hanya data source pertama yang diisi password; sisanya dibuat dengan *Duplicate*/*Make a copy* lalu *Edit connection* ke view lain. `v_market_gap`, `v_city_gap`, `v_commodity_summary`, dan `v_event_summary` adalah salinan *embedded* (tersimpan di dalam laporan). Agregasi bawaan kolom angka: **Average**. Data freshness bawaan 12 jam.

**Tema (sama dengan grafik README dan halaman web, `src/style.py`).** Latar halaman `#f3f2ef`, kartu putih dengan garis tepi `#e4e3de`, sudut 12 px, tanpa bayangan. Font Roboto (Inter tidak tersedia di Data Studio). Palet seri: `#2a78d6`, `#eb6834`, `#1baf7a`, `#eda100`. Setiap halaman punya header gelap `#0e1621` berisi judul, subjudul pendek (potongan kata dipisah "·", bukan kalimat), tautan **Metode ↗** ke bagian metode di halaman web, dan pil **Data per …** di kanan.

**Teks: nama, bukan kalimat.** Judul grafik berupa nama singkat ("Harga mingguan (Rp/kg)"), bukan temuan. Alasannya: temuan dengan angka di judul ("Cabai paling tidak stabil, CV 31%") ikut basi kalau data diperbarui, sedangkan angka di kartu dan grafik selalu benar. Paragraf catatan di bawah grafik dihapus; penjelasan metode cukup di halaman web lewat tautan Metode.

**Warna naik/turun, hanya kalau berarti.** Oranye `#c4501f` = naik atau lebih mahal, biru `#2a78d6` = turun atau lebih murah. Dipilih biru–oranye, bukan hijau–merah, karena aman untuk buta warna dan sama dengan halaman web. Warna hanya dipakai kalau perubahannya minimal ±5%; di bawah itu angka tetap abu-abu `#52514e`, supaya mata langsung tertuju ke yang benar-benar bergerak (di halaman 1 hanya bawang merah +11,7% yang oranye). Angka perubahan juga diberi tanda ▲/▼ atau +/−, jadi arahnya tidak bergantung pada warna saja.

**Halaman 1 — Ringkasan**
- Kontrol di atas kartu: Jenis pasar (bawaan Pasar tradisional), Kota, Kelompok komoditas
- Kartu angka untuk 4 bahan utama katering: cabai rawit merah, cabai merah keriting, bawang merah, beras medium I. Tiap kartu = dua scorecard dari `v_latest_price` dengan filter komoditas sendiri (`Kartu: ...`): harga terakhir (angka besar) dan `change_30d` dengan format kustom `▲ +0.0% dalam 30 hari` + pewarnaan bersyarat (≥ 5% oranye, ≤ −5% biru). Kartu ikut kontrol jenis pasar dan kota
- Tabel harga terakhir dan perubahan 30 hari. Kolom perubahan diberi format `+0.0%;-0.0%`, jadi angkanya sama persis dengan kartu (+11.7%, bukan 11.69%)
- Grafik batang "Variasi harga dalam setahun (CV)": batang abu-abu `#c9c8c3`, CV ≥ 20% (empat jenis cabai dan bawang merah) disorot abu-abu tua `#3d4b5c` dengan label putih lewat aturan bersyarat "Bars and data labels". Bukan biru, supaya biru dan oranye di dashboard dan halaman web hanya berarti turun/lebih murah dan naik/lebih mahal

**Halaman 2 — Tren & musim**
- Kontrol di atas kartu: Komoditas, Jenis pasar, Kota. Kontrol berlaku lintas data source karena nama kolomnya sama
- Empat kartu, masing-masing dengan baris kedua sebagai pembanding:
  - Harga terakhir + perubahan 30 hari (`v_latest_price`)
  - Variasi harga setahun (CV, 5 kota) + "peringkat 1 dari 21" (`v_commodity_summary`)
  - Menjelang Lebaran dan Menjelang Natal: **median** perubahan per tahun + "naik X dari N tahun · min s.d. maks" (`v_event_summary` dengan filter `Momen: Lebaran` / `Momen: Natal`)
- Kenapa median, bukan rata-rata: untuk cabai rawit merah, rata-rata menjelang Lebaran adalah −8%, padahal polanya terbelah (2022–2024 sekitar −30%, 2025–2026 naik +25% s.d. +32%). Rata-rata Natal +29% terdongkrak satu tahun ekstrem (2025: +82%), sedangkan mediannya +13%. Median ditambah "naik X dari N tahun" dan rentangnya lebih jujur untuk data 4–5 tahun
- Time series mingguan "Harga mingguan (Rp/kg)" (ISO Year Week) dengan seri `price_event` oranye untuk 28 hari menjelang Lebaran/Natal
- Pola musiman per bulan (`AVG(seasonal_index) - 100`) dan tabel perubahan per tahun (format `+0'%';-0'%'`, sama dengan kartu)

**Halaman 3 — Kota & pasar**
- Pasar modern vs tradisional (`v_market_gap`): batang horizontal terurut. Data Studio tidak bisa mewarnai batang menurut tanda nilai, jadi `median_gap_pct` dipecah menjadi dua metrik terhitung yang ditumpuk: `AVG(CASE WHEN median_gap_pct > 0 THEN median_gap_pct END)` (oranye) dan versi `< 0` (biru)
- Antar kota (`v_city_gap`): pivot komoditas x kota dengan skala warna divergen simetris −15% biru → 0 netral `#f7f6f3` → +15% oranye. Nama kota dipersingkat dengan field terhitung `REPLACE(city, "Kota ", "")`; kolom diurutkan dari kota termahal. Nilai yang dibulatkan jadi nol dipaksa 0 lewat `CASE WHEN ABS(AVG(median_rel_pct)) < 0.5 THEN 0 ELSE AVG(median_rel_pct) END`, supaya tidak tampil "-0%"
- Halaman ini tidak punya kontrol jenis pasar: grafik pasar justru membandingkan kedua jenis pasar, dan tabel kota memakai pasar tradisional saja

**Dicek di mode tampilan (3 Des 2026):** kartu cocok dengan tabel dan SQL (cabai rawit merah 73.660, ▲4,9%; bawang merah 40.500, ▲11,7%; CV cabai rawit merah 31%, peringkat 1 dari 21; Lebaran −30%, naik 2 dari 5 tahun, −34% s.d. +32%; Natal +13%, naik 4 dari 4 tahun, +8% s.d. +82%; "Data per 1 Des 2026"), selisih pasar modern cabai merah keriting +74% dan beras/gula −1 s.d. −10% (Q4), Bogor −20% untuk cabai merah besar dan Jakarta Pusat +14% untuk bawang putih (Q5). `v_market_gap` dan `v_city_gap` identik dengan query yang dulu ada di `src/build_site.py`; halaman web sekarang membaca view yang sama, begitu juga `v_event_summary` dan `v_commodity_summary` untuk kartu temuan dan bab Lebaran & Natal.

**Keterbatasan yang diketahui (batas Data Studio):**
- Pemisah ribuan mengikuti lokal Data Studio/penonton (73,660, bukan 73.660).
- Pivot kota menampilkan "+0%" untuk nilai nol, karena format kustom Data Studio tidak mendukung bagian ketiga (nol).
- Header pivot "Kota / Selisih dari rata-rata 5 kota (%)" dibuat otomatis dan tidak bisa dihapus.
- Kontrol Kota tidak memengaruhi kartu CV dan Lebaran/Natal di halaman 2, karena angkanya ringkasan 5 kota. Ini sengaja diberi label "5 kota".
- Belum ada filter tahun untuk grafik CV.

**Prediksi: tidak ada di dashboard.** Hasil prediksi (grafik 8 minggu uji, backtest, dan prediksi 4 minggu ke depan) ada di `README.md`, `reports/`, dan versi interaktifnya di halaman web (`python -m src.build_site`, https://batakers.github.io/harga-pangan-jabodetabek/#prediksi). Kalau nanti ingin ditambahkan: muat `reports/forecast_holdout.csv` dan `reports/forecast_next4w_interval.csv` ke tabel di Neon, lalu buat time series aktual vs prediksi dengan pita rentang.

## Tautan

- Dashboard (Unlisted: siapa pun yang punya tautan bisa melihat, tidak muncul di pencarian): https://datastudio.google.com/reporting/4c19decc-894d-482c-9d4b-63d30e3733ec
