# Kualitas Data

Hasil menjalankan `sql/03_quality_checks.sql` di database Neon setelah `python -m src.load_db` (3 Des 2026). Data: 5 kota × 2 jenis pasar, 3 Jan 2022 – 1 Des 2026, 205 deret waktu (tradisional 21 varian × 5 kota, modern 20 varian × 5 kota).

Cara menjalankan: buka SQL Editor di console Neon, lalu jalankan query satu per satu. Kalau dijalankan lewat Python (pandas/psycopg), tanda `%` di komentar bisa dibaca sebagai placeholder parameter. Buang baris komentar dulu, atau tulis `%%`.

## Ringkasan per query

| Query | Hasil |
|---|---|
| 1. Jumlah hari per deret | Semua 205 deret mulai 3 Jan 2022 dan berakhir 1 Des 2026. Dari 1.282 hari kerja: tradisional 1.247–1.262 hari ada harga, modern 865–1.264 |
| 2. Hari kerja tanpa harga | Terbanyak: Beras Kualitas Bawah I dan II, modern, Kota Bekasi (417 hari). Sisanya umumnya di bawah 100 |
| 3. Lonjakan harian >50% | 51 lonjakan: 38 di pasar modern, 13 di tradisional. Per kelompok: cabai 39, minyak goreng 9, beras 2, daging 1 |
| 4. Baris staging tanpa harga | Angkanya **sama persis** dengan query 2 untuk semua 205 deret. PIHPS menulis semua hari kerja sebagai kolom (isi `-` kalau kosong), jadi "hari kerja tanpa harga" = "baris dengan harga NULL". Untuk data ini, query 2 dan 4 saling mengonfirmasi |
| 5. Duplikat di staging | 0. Di `fact_daily_price` duplikat tidak mungkin terjadi karena PRIMARY KEY |

## Temuan

### 1. Salah input: Beras Kualitas Super II, Kota Bogor, tradisional, 4 Apr 2022

Harga 13.750 → **45.250** → 13.750 keesokan harinya. Dari 51 lonjakan, hanya ini yang langsung kembali ke harga semula besoknya. Hampir pasti salah ketik di sumber.

### 2. Anomali kecil satu hari: Kota Jakarta Pusat, tradisional, 10 Jan 2022

Semua 6 varian beras turun 2–9% (mis. Medium I: 14.000 → 12.800 → 14.050), dan daging ayam naik 39.750 → 44.500 → 41.000. Semuanya kembali ke harga semula keesokan harinya. Kemungkinan hari itu harga diambil dari pasar sampel yang berbeda. Query 3 tidak menangkap ini karena ambangnya 50%. Pola "menyimpang satu hari lalu kembali" butuh cek tersendiri kalau ingin dicari secara sistematis.

### 3. Kejadian nyata: minyak goreng kemasan di pasar modern, Jan–Apr 2022

Harga di pasar modern tertahan tepat **14.000** dari akhir Januari sampai 21 Maret 2022, lalu melompat ke 24.000–27.000 pada 22 Maret 2022, serentak di 8 deret. Di periode yang sama ada data kosong 14–19 hari kerja berturut-turut di Depok, Bogor, dan Bekasi. Pola ini cocok dengan kebijakan harga eceran tertinggi (HET) minyak goreng 2022: harga Rp14.000/liter sejak akhir Januari, lalu HET minyak kemasan dicabut pertengahan Maret 2022. Data kosong cocok dengan rak yang kosong saat kelangkaan. **Verifikasi dengan sumber berita sebelum dikutip di README.** Ini bukan error, jadi jangan dibuang. Malah bagus dijadikan anotasi di dashboard.

### 4. Lonjakan cabai serentak di banyak kota

- 17 Okt 2023, pasar modern: 9 deret cabai (merah besar, keriting, rawit merah) naik 57–94% di hari yang sama
- 20 Jun 2025, pasar tradisional: 5 deret cabai naik 55–93%. Turunnya bertahap selama sepekan (Bekasi, Cabai Merah Keriting: 38.750 → 75.000 → 60.000 → 51.250 → 47.500 → 43.750)

Turun bertahap dan terjadi di banyak kota sekaligus, jadi kemungkinan besar ini kejadian nyata, misalnya pasokan terganggu, bukan salah input. Cabai memang komoditas paling fluktuatif, dan ini relevan untuk pertanyaan bisnis no. 1.

### 5. Harga pasar modern jarang diperbarui

Porsi hari yang harganya sama persis dengan hari sebelumnya:

| | Semua komoditas | Cabai |
|---|---|---|
| Tradisional | 82% | 51% |
| Modern | 94% | 88% |

Harga pasar modern bergerak seperti tangga: diam berminggu-minggu lalu melompat. Ini menjelaskan kenapa 38 dari 51 lonjakan ada di pasar modern. Akibatnya untuk forecasting: deret pasar tradisional lebih mencerminkan pergerakan harian.

### 6. Data hilang panjang: Beras Kualitas Bawah I dan II, modern, Kota Bekasi

Kosong **389 hari kerja berturut-turut**, 3 Apr 2024 – 29 Sep 2025. Kemungkinan produk tidak dijual atau tidak dicatat di pasar sampel. Rentang kosong terpanjang berikutnya hanya 41 hari (Beras Kualitas Super I, Bekasi modern, Mei–Jul 2024).

### 7. Hari libur

Lihat bagian "Hari libur nasional" di `docs/SUMBER-DATA.md`: tanggal kosong total tidak konsisten antar-tahun dan antar-jenis pasar.

## Penanganan

Data mentah dan `fact_daily_price` tidak diubah. Penanganan dilakukan di lapisan analisis supaya keputusan bisa ditinjau ulang. Untuk mengeluarkan data lain, tambahkan baris di `dq_exclusions` (bagian bawah `sql/02_transform.sql`), lalu jalankan `python -m src.load_db`.

| Temuan | Usulan | Kapan |
|---|---|---|
| 1. Beras Bogor 4 Apr 2022 | **Diterapkan (3 Des 2026).** Dicatat di tabel `dq_exclusions` (diisi di `sql/02_transform.sql`); view `v_daily_price` menyaringnya, dan semua query analisis serta view dashboard membaca view itu. Efeknya terlihat di Q1: CV Beras Kualitas Super II 2022 turun dari 7,6 ke 4,2 | Minggu 3 |
| 2. Jakarta Pusat 10 Jan 2022 | Biarkan. Dampaknya kecil (2–9%, satu hari) | — |
| 3. Minyak goreng 2022 | Simpan. Beri anotasi di dashboard | Minggu 3 |
| 4. Lonjakan cabai | Simpan. Kejadian nyata | — |
| 5. Pasar modern jarang diperbarui | Forecasting memakai pasar tradisional | Minggu 4 |
| 6. Beras Bawah Bekasi modern | Jangan diinterpolasi (1,5 tahun terlalu panjang). Keluarkan kedua deret ini dari perbandingan antar-kota, atau sebutkan di keterbatasan | Minggu 2–3 |
| Hari kosong umumnya | Biarkan NULL di database. Untuk forecasting, putuskan di Minggu 4: isi dengan harga terakhir (forward fill) atau pakai model yang menerima data kosong | Minggu 4 |
