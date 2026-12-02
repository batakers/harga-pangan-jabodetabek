# Sumber Data

## Utama: PIHPS Nasional (Bank Indonesia)

- Situs: https://www.bi.go.id/hargapangan
- Dikelola Bank Indonesia sejak 2016. Mencakup semua provinsi dan empat jenis pasar: tradisional, modern, pedagang besar, produsen.
- Harga dicatat setiap **hari kerja**. Jadi wajar kalau akhir pekan dan hari libur tidak ada datanya. Ini bukan error, tapi harus diperhitungkan saat cek kualitas dan forecasting.
- Mencakup 10 komoditas strategis: beras, bawang merah, bawang putih, cabai merah, cabai rawit, daging ayam ras, daging sapi, telur ayam ras, gula pasir, minyak goreng. Beberapa komoditas punya lebih dari satu kualitas (misalnya cabai merah besar dan cabai merah keriting). Simpan nama kualitas itu apa adanya di kolom `commodity`.

### Cara mengunduh (dicek langsung di situs, 2 Des 2026)

1. Buka menu **Tabel Harga** (dropdown di header). Ada 4 jenis pasar × 2 tampilan, masing-masing punya URL sendiri:
   `https://www.bi.go.id/hargapangan/TabelHarga/{PasarTradisional|PasarModern|PedagangBesar|Produsen}{Daerah|Komoditas}`
2. Pilih tampilan:
   - **Berdasarkan Daerah**: baris = semua komoditas, untuk wilayah yang dipilih. Harga = rata-rata semua pasar di wilayah itu ("Pasar: Semua Pasar").
   - **Berdasarkan Komoditas**: baris = wilayah (provinsi; ada opsi **Tampilkan Kab./Kota**), untuk satu komoditas. Satuan tertulis di judul, mis. "Beras (kg)".
3. Centang komoditas, provinsi (DKI Jakarta, Jawa Barat, Banten), lalu kabupaten/kota.
4. **Tipe Laporan**: Laporan Harian / Mingguan / Bulanan / Grafis. Pilih **Harian**.
5. Atur Tanggal Mulai dan Tanggal Selesai.
6. Klik **Lihat Laporan**, lalu tombol hijau **Download**.
   - File `.xlsx` dibuat **di browser** (DevExtreme grid export + jszip), bukan diunduh dari server. Klik Download di browser biasa (Chrome/Edge). Browser pane Claude Code memblokir unduhan jenis ini.
   - Data 2022 tersedia (contoh Jan 2022, Kota Jakarta Pusat, sudah dicek).

### Batas rentang tanggal per unduhan (dites 2 Des 2026, Kota Jakarta Pusat, harian)

| Rentang | Hasil |
|---|---|
| 1 bulan | beberapa detik |
| 1 tahun (2022) | berhasil, ±100 detik, 260 kolom tanggal |
| 5 tahun (2022–2026) | tidak selesai setelah 90+ detik, tanpa pesan error |

Waktu 1 tahun mungkin termasuk antre di belakang request 5 tahun yang masih berjalan. Praktisnya: **unduh per tahun**.

### Hari libur nasional = kolom berisi `-`

Kolom tanggal mencakup semua hari kerja Senin–Jumat, **termasuk hari libur nasional dan cuti bersama**. Di hari-hari itu semua komoditas bernilai `-`. Tahun 2022 ada 14 tanggal seperti ini, termasuk **seluruh minggu Lebaran (29 Apr, 2–6 Mei)**. Penting untuk Minggu 4: data kosong di sekitar Lebaran artinya pasar libur, bukan harga turun.

### Cadangan teknis: endpoint JSON di balik tabel

Tabel web mengambil data dari endpoint JSON (tidak terdokumentasi resmi, bisa berubah sewaktu-waktu):

```
GET https://www.bi.go.id/hargapangan/WebSite/TabelHarga/GetGridDataDaerah
    ?price_type_id=1          # 1 = pasar tradisional (cek nilai jenis pasar lain di halaman masing-masing)
    &province_id=13&regency_id=34   # contoh: DKI Jakarta, Kota Jakarta Pusat
    &comcat_id=&market_id=    # kosong = semua komoditas, semua pasar
    &tipe_laporan=1           # 1 = harian
    &start_date=2022-01-01&end_date=2022-01-31
```

Respons: `{"data": [{"no": "I", "name": "Beras", "level": 1, "03/01/2022": "13,550", ...}, ...]}`. `level` 1 = baris kelompok, 2 = varian. Ada juga `GetRefMarket?ref_regency_id=...` yang mengisyaratkan data per pasar mungkin tersedia lewat `market_id`.

Pakai hanya kalau unduh manual tidak praktis, dan ikuti bagian Etika di bawah (beri jeda antar-request).

### Format file `.xlsx` hasil Download (dicek dari file contoh, 2 Des 2026)

- Satu sheet bernama `Sheet`. **Tidak ada baris judul atau metadata**: baris 1 langsung header. Provinsi, kota, jenis pasar, dan periode **tidak ada di file**, jadi harus disimpan di nama file (lihat aturan di `data/raw/CATATAN_UNDUHAN.md`).
- Header: `No`, `Komoditas (Rp)`, lalu satu kolom per hari kerja dengan format `03/ 01/ 2022` (hari/bulan/tahun, ada spasi setelah garis miring) → **tabel lebar**, perlu `pd.melt()`.
- **Semua sel bertipe teks**, termasuk harga: `"13,550"` dengan **koma** sebagai pemisah ribuan. Kolom `No` juga teks.
- **Baris bertingkat**: `No` berupa angka romawi (`I`, `II`, ...) = baris kelompok (rata-rata), `No` berupa angka (`1`, `2`, ...) = varian. Buang baris kelompok supaya tidak dihitung dua kali. File contoh: 10 baris kelompok + 21 varian.
- Satuan **tidak ada** di file (hanya "(Rp)"). Menurut data referensi komoditas PIHPS (kolom `denomination`), **semua komoditas bersatuan kg, termasuk minyak goreng**. Ini disimpan di `UNIT_BY_GROUP` di `src/ingest.py`.
- Nama komoditas bisa punya spasi di ujung (`"Cabai Merah Keriting "`), jadi perlu di-strip.
- Data kosong ditulis `-` di web. File contoh Jan 2022 kebetulan tidak punya sel kosong, jadi tetap tangani `-` dan sel kosong.
- Hati-hati: `openpyxl.load_workbook(read_only=True)` salah membaca ukuran sheet (hanya 1×3). Baca tanpa `read_only`, atau pastikan jumlah baris hasil `pd.read_excel()` = 31.

### Kota yang tersedia (Jabodetabek)

Pasar tradisional dan modern sama-sama hanya punya: **Kota Jakarta Pusat, Kota Bogor, Kota Depok, Kota Bekasi, Kota Tangerang**. Kota lain di DKI dan kabupaten Bodetabek tidak tersedia.

### Daftar komoditas dan varian (nama persis di PIHPS)

| Kelompok | Varian |
|---|---|
| Beras | Beras Kualitas Bawah I, Bawah II, Medium I, Medium II, Super I, Super II |
| Daging Ayam | Daging Ayam Ras Segar |
| Daging Sapi | Daging Sapi Kualitas 1, Kualitas 2 |
| Telur Ayam | Telur Ayam Ras Segar |
| Bawang Merah | Bawang Merah Ukuran Sedang |
| Bawang Putih | Bawang Putih Ukuran Sedang |
| Cabai Merah | Cabai Merah Besar, Cabai Merah Keriting |
| Cabai Rawit | Cabai Rawit Hijau, Cabai Rawit Merah |
| Minyak Goreng | Minyak Goreng Curah, Kemasan Bermerk 1, Kemasan Bermerk 2 |
| Gula Pasir | Gula Pasir Kualitas Premium, Gula Pasir Lokal |

### Tips format file

- File `.xls` dari situs pemerintah kadang sebenarnya tabel HTML. Kalau `pd.read_excel()` gagal, coba:
  - `pd.read_excel(path, engine="xlrd")` untuk `.xls` asli
  - `pd.read_html(path)` kalau isinya HTML
- Periksa baris judul di atas tabel, format tanggal (bisa bahasa Indonesia, misalnya "02 Des 2026"), dan pemisah ribuan (titik) pada angka harga.
- Tanda "-" atau sel kosong berarti tidak ada data. Ubah jadi kosong (NaN), jangan jadi 0.

### Etika

- Utamakan fitur unduh resmi. Kalau terpaksa mengambil data otomatis, beri jeda antar-request dan ambil secukupnya.
- Selalu cantumkan sumber "Bank Indonesia – PIHPS Nasional" di README dan dashboard.

## Cadangan: Badan Pangan Nasional

- Rata-rata harga pangan bulanan (tingkat konsumen dan produsen, nasional dan provinsi) tersedia di https://data.go.id
- Datanya bulanan, jadi cocok untuk analisis tren, tapi kurang detail untuk forecasting harian.
