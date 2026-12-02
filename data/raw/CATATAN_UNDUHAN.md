# Catatan Unduhan

Catat setiap file yang diunduh ke folder ini supaya data bisa diambil ulang dengan filter yang sama.

## Aturan nama file

File PIHPS (JSON maupun Excel) **tidak menyimpan** provinsi, kota, jenis pasar, atau periode di dalamnya. Isinya hanya tabel. Jadi info itu disimpan di nama file:

```
pihps_{market_type}_{kab-kota}_{tanggal-mulai}_{tanggal-selesai}.json   (dari python -m src.download)
pihps_{market_type}_{kab-kota}_{tanggal-mulai}_{tanggal-selesai}.xlsx   (dari tombol Download, manual)
contoh: pihps_traditional_kota-jakarta-pusat_2022-01-01_2022-12-31.json
```

- `market_type`: `traditional`, `modern`, `wholesale`, atau `producer` (sama dengan kontrak di `src/ingest.py`)
- `kab-kota`: nama di PIHPS, huruf kecil, spasi diganti `-` (mis. `kota-bogor`)
- `src/download.py` memberi nama otomatis. File Excel dari situs selalu bernama `Tabel Harga Berdasarkan Daerah.xlsx`, jadi ganti namanya segera setelah diunduh.
- Jangan simpan dua file dengan tanggal yang tumpang-tindih di level atas `data/raw/` (mis. JSON dan Excel untuk periode sama): `validate()` akan menolaknya sebagai duplikat. File yang tidak dipakai dipindah ke `contoh/` atau `arsip/`, yang tidak dibaca `src/ingest.py`.

## Daftar unduhan

| Tanggal unduh | Nama file | Jenis pasar | Komoditas | Provinsi | Kab/Kota | Periode data | Jenis laporan |
|---|---|---|---|---|---|---|---|
| 2026-12-02 | contoh/pihps_traditional_kota-jakarta-pusat_2022-01-01_2022-01-31.xlsx | Tradisional (Berdasarkan Daerah) | Semua (10 kelompok, 21 varian) | DKI Jakarta | Kota Jakarta Pusat | 2022-01-01 s.d. 2022-01-31 (21 hari kerja, mulai 3 Jan) | harian |
| 2026-12-02 | contoh/pihps_traditional_kota-jakarta-pusat_2022-01-01_2022-12-31.xlsx | Tradisional (Berdasarkan Daerah) | Semua (10 kelompok, 21 varian) | DKI Jakarta | Kota Jakarta Pusat | 2022-01-01 s.d. 2022-12-31 (260 hari kerja, 3 Jan–30 Des) | harian |
| 2026-12-02 | pihps_{traditional,modern}_{5 kota}_{tahun}-01-01_{tahun}-12-31.json (50 file, lewat `python -m src.download`) | Tradisional + Modern | Semua (tradisional 21 varian, modern 20) | DKI Jakarta, Jawa Barat, Banten | Kota Jakarta Pusat, Bogor, Depok, Bekasi, Tangerang | 2022-01-01 s.d. 2026-12-01, per tahun (file 2026 berakhir 2026-12-01) | harian |

File contoh Januari dipindah ke `contoh/` karena isinya sudah tercakup file 2022. Kedua file dicocokkan: 441 baris Januari identik. `src/ingest.py` hanya membaca file di level atas `data/raw/`, jadi file di `contoh/` tidak ikut dan tidak menimbulkan duplikat.

File Excel 2022 juga dipindah ke `contoh/` setelah dicocokkan dengan JSON untuk periode yang sama: 5.460 baris hasil `read_pihps_file()` identik. Sejak itu `data/raw/` hanya berisi JSON.

Catatan unduhan JSON (log: `data/interim/download_log.txt`):
- 50 file = 2 jenis pasar × 5 kota × 5 tahun. File `traditional_kota-jakarta-pusat_2022` diunduh lebih dulu sebagai uji coba, 49 sisanya dalam satu kali jalan.
- Per file 37–143 detik, 159–181 KB. Total ±55 menit termasuk jeda 10 detik.
- `traditional_kota-bogor_2026` gagal sekali karena koneksi putus di tengah respons (`IncompleteRead`). Berhasil saat script dijalankan ulang, ukuran file sama dengan yang diharapkan server (164.719 byte).
- Untuk memperbarui data 2026 ke tanggal terbaru: `python -m src.download --refresh`. File lama pindah ke `arsip/`; tambahkan baris baru di tabel ini.
