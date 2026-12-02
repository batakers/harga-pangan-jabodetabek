# Sumber Data

## Utama: PIHPS Nasional (Bank Indonesia)

- Situs: https://www.bi.go.id/hargapangan
- Dikelola Bank Indonesia sejak 2016. Mencakup semua provinsi dan empat jenis pasar: tradisional, modern, pedagang besar, produsen.
- Harga dicatat setiap **hari kerja**. Jadi wajar kalau akhir pekan dan hari libur tidak ada datanya. Ini bukan error, tapi harus diperhitungkan saat cek kualitas dan forecasting.
- Mencakup 10 komoditas strategis: beras, bawang merah, bawang putih, cabai merah, cabai rawit, daging ayam ras, daging sapi, telur ayam ras, gula pasir, minyak goreng. Beberapa komoditas punya lebih dari satu kualitas (misalnya cabai merah besar dan cabai merah keriting). Simpan nama kualitas itu apa adanya di kolom `commodity`.

### Cara utama: `python -m src.download`

Script mengambil data dari endpoint JSON yang dipanggil halaman Tabel Harga saat tombol "Lihat Laporan" diklik. Satu request = satu kota × satu jenis pasar × satu tahun, dengan jeda 10 detik antar-request. Respons disimpan apa adanya sebagai `.json` di `data/raw/`. Detail ada di docstring `src/download.py`.

Kenapa tidak unduh manual: 50 file × ±100 detik loading + klik Save + ganti nama satu per satu. Script membuat data bisa diambil ulang dengan satu perintah (*reproducible*). Hasilnya sudah dicocokkan dengan Excel dari tombol Download: untuk 2022 Kota Jakarta Pusat pasar tradisional, 5.460 baris hasil `read_pihps_file()` identik.

Risiko: endpoint ini **tidak terdokumentasi resmi** dan bisa berubah. Kalau script gagal karena format berubah, kembali ke unduh manual di bawah (`src/ingest.py` tetap bisa membaca `.xlsx`).

```
GET https://www.bi.go.id/hargapangan/WebSite/TabelHarga/GetGridDataDaerah
    ?price_type_id=1          # 1 = tradisional, 2 = modern, 3 = pedagang besar, 4 = produsen
    &province_id=13&regency_id=34
    &comcat_id=&market_id=    # kosong = semua komoditas, rata-rata semua pasar
    &tipe_laporan=1           # 1 = harian
    &start_date=2022-01-01&end_date=2022-12-31
```

ID diambil dari endpoint referensi di folder yang sama (`GetRefPriceType`, `GetRefProvince`, `GetRefRegency?price_type_id=..&ref_prov_id=..`), dicek 2 Des 2026:

| Kota | province_id | regency_id |
|---|---|---|
| Kota Jakarta Pusat | 13 (DKI Jakarta) | 34 |
| Kota Bogor | 12 (Jawa Barat) | 31 |
| Kota Depok | 12 | 32 |
| Kota Bekasi | 12 | 30 |
| Kota Tangerang | 11 (Banten) | 26 |

Format respons: `{"data": [{"no": "I", "name": "Beras", "level": 1, "03/01/2022": "13,550", ...}, ...]}`. Isinya baris yang sama dengan file Excel, dengan perbedaan kecil:
- `no` berupa angka (`1`) untuk varian dan teks romawi (`"I"`) untuk kelompok. `level` 1 = kelompok, 2 = varian.
- Kunci tanggal `03/01/2022` (tanpa spasi). Di Excel tertulis `03/ 01/ 2022`.
- Harga tetap teks dengan koma ribuan, data kosong tetap `-`, dan spasi di ujung nama tetap ada (`"Cabai Merah Keriting "`).
- Endpoint tidak perlu login atau cookie.

Ada juga `GetRefMarket?ref_regency_id=...`, yang mengisyaratkan data per pasar mungkin tersedia lewat `market_id`. Belum dipakai.

### Cara manual lewat browser (dicek langsung di situs, 2 Des 2026)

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
| 1 tahun (2022), browser | berhasil, ±100 detik, 260 kolom tanggal |
| 1 tahun, script (50 file, 2022–2026) | berhasil, 37–143 detik per file, 159–181 KB JSON |
| 5 tahun (2022–2026) | tidak selesai setelah 90+ detik, tanpa pesan error |

Waktu 1 tahun di browser mungkin termasuk antre di belakang request 5 tahun yang masih berjalan. Praktisnya: **unduh per tahun**.

### Hari libur nasional = kolom berisi `-`

Kolom tanggal mencakup semua hari kerja Senin–Jumat, **termasuk hari libur nasional dan cuti bersama**. Di hari-hari itu semua komoditas bisa bernilai `-`. Tahun 2022 ada 14 tanggal seperti ini, termasuk **seluruh minggu Lebaran (29 Apr, 2–6 Mei)**. Penting untuk Minggu 4: data kosong di sekitar Lebaran artinya pasar libur, bukan harga turun.

Setelah semua data diunduh, ternyata pola ini **tidak sama setiap tahun** (dicek dari `food_prices.csv`, 2 Des 2026):

| Jenis pasar | Tanggal yang kosong untuk semua kota dan komoditas |
|---|---|
| Tradisional | 2022: 14 tanggal, 2023: 2 (25–26 Des), 2024–2026: tidak ada |
| Modern | 2022: 1, 2023: 8, 2024: 1, 2025: 1, 2026: 5. Minggu Lebaran 2022 tetap ada datanya |

Jadi jangan menganggap "hari libur = kosong". Tandai tanggal kosong dari datanya sendiri, bukan dari kalender libur.

### Pasar modern

Pasar modern hanya punya **20 varian**: tidak ada Minyak Goreng Curah (minyak curah memang tidak dijual di supermarket). Format JSON-nya sama dengan pasar tradisional. Harga kosong lebih banyak dibanding pasar tradisional: Kota Bekasi 8%, kota lain 1,5–4,7% (tradisional ±1,7% di semua kota).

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
- Proyek ini memakai endpoint JSON karena unduh manual 50 file tidak praktis. Script memanggil endpoint yang sama dengan halaman web, satu request per kota-pasar-tahun, dengan jeda 10 detik. File yang sudah ada tidak diunduh ulang, jadi seluruh data cukup diambil sekali (±50 request).
- Selalu cantumkan sumber "Bank Indonesia – PIHPS Nasional" di README dan dashboard.

## Cadangan: Badan Pangan Nasional

- Rata-rata harga pangan bulanan (tingkat konsumen dan produsen, nasional dan provinsi) tersedia di https://data.go.id
- Datanya bulanan, jadi cocok untuk analisis tren, tapi kurang detail untuk forecasting harian.
