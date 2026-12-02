# Sumber Data

## Utama: PIHPS Nasional (Bank Indonesia)

- Situs: https://www.bi.go.id/hargapangan
- Dikelola Bank Indonesia sejak 2016. Mencakup semua provinsi dan empat jenis pasar: tradisional, modern, pedagang besar, produsen.
- Harga dicatat setiap **hari kerja**. Jadi wajar kalau akhir pekan dan hari libur tidak ada datanya. Ini bukan error, tapi harus diperhitungkan saat cek kualitas dan forecasting.
- Mencakup 10 komoditas strategis: beras, bawang merah, bawang putih, cabai merah, cabai rawit, daging ayam ras, daging sapi, telur ayam ras, gula pasir, minyak goreng. Beberapa komoditas punya lebih dari satu kualitas (misalnya cabai merah besar dan cabai merah keriting). Simpan nama kualitas itu apa adanya di kolom `commodity`.

### Cara mengunduh (berdasarkan manual PIHPS 2017)

Tampilan situs sekarang bisa berbeda dari manual. Cek langsung, lalu perbarui catatan ini.

1. Buka menu **Tabel Harga**
2. Pilih jenis pasar (tradisional / modern / pedagang besar)
3. Pilih tampilan **berdasarkan komoditas** atau **berdasarkan daerah**
4. Pilih komoditas, provinsi, dan kabupaten/kota
5. Pilih jenis laporan **harian**
6. Atur tanggal awal dan akhir
7. Tampilkan data, lalu klik tombol **Excel** untuk mengunduh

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
