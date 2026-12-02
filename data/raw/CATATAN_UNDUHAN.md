# Catatan Unduhan

Catat setiap file yang diunduh ke folder ini supaya data bisa diambil ulang dengan filter yang sama.

## Aturan nama file

File Excel PIHPS **tidak menyimpan** provinsi, kota, jenis pasar, atau periode di dalamnya. Isinya hanya tabel. Jadi info itu disimpan di nama file:

```
pihps_{market_type}_{kab-kota}_{tanggal-mulai}_{tanggal-selesai}.xlsx
contoh: pihps_traditional_kota-jakarta-pusat_2022-01-01_2022-01-31.xlsx
```

- `market_type`: `traditional`, `modern`, `wholesale`, atau `producer` (sama dengan kontrak di `src/ingest.py`)
- `kab-kota`: nama di PIHPS, huruf kecil, spasi diganti `-` (mis. `kota-bogor`)
- Nama asli dari situs selalu `Tabel Harga Berdasarkan Daerah.xlsx`. Ganti namanya segera setelah diunduh.

## Daftar unduhan

| Tanggal unduh | Nama file | Jenis pasar | Komoditas | Provinsi | Kab/Kota | Periode data | Jenis laporan |
|---|---|---|---|---|---|---|---|
| 2026-12-02 | contoh/pihps_traditional_kota-jakarta-pusat_2022-01-01_2022-01-31.xlsx | Tradisional (Berdasarkan Daerah) | Semua (10 kelompok, 21 varian) | DKI Jakarta | Kota Jakarta Pusat | 2022-01-01 s.d. 2022-01-31 (21 hari kerja, mulai 3 Jan) | harian |
| 2026-12-02 | pihps_traditional_kota-jakarta-pusat_2022-01-01_2022-12-31.xlsx | Tradisional (Berdasarkan Daerah) | Semua (10 kelompok, 21 varian) | DKI Jakarta | Kota Jakarta Pusat | 2022-01-01 s.d. 2022-12-31 (260 hari kerja, 3 Jan–30 Des) | harian |

File contoh Januari dipindah ke `contoh/` karena isinya sudah tercakup file 2022. Kedua file dicocokkan: 441 baris Januari identik. `src/ingest.py` hanya membaca file di level atas `data/raw/`, jadi file di `contoh/` tidak ikut dan tidak menimbulkan duplikat.
