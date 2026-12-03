# Redesign halaman web (GitHub Pages): cerita per bab

Tanggal: 4 Des 2026 · Status: disetujui Faiz (4 Des 2026) dan sudah dibangun

## Maksud

Halaman `site/index.html` (dibuat oleh `src/build_site.py`, live di https://batakers.github.io/harga-pangan-jabodetabek/) adalah wajah publik proyek. Yang membuka kemungkinan besar recruiter yang membaca sekilas, lalu interviewer yang membaca lebih dalam. Faiz minta halaman ini di-redesign dan memilih susunan **cerita per bab** (bukan dashboard bento, bukan studi kasus).

Ada juga masalah kejujuran: setelah dashboard diperbaiki (3 Des 2026), web sekarang memberi jawaban berbeda untuk pertanyaan yang sama (rata-rata vs median Lebaran, warna untuk +0,1%).

## Tujuan

- Dalam sekilas, pembaca tahu apa proyek ini, 4 temuan utamanya, dan skill yang dipakai.
- Angka di web sama dengan dashboard: dibaca dari view yang sama bila ada.
- Teks pendek: tiap bab berisi judul temuan, 1–2 kalimat pengantar, dan grafik. Catatan panjang masuk ke bagian yang bisa dibuka (`<details>`).
- Nyaman di HP (375 px), tablet (768 px), dan desktop (1440 px).

## Bukan tujuan

- Tidak ada data, model, atau grafik jenis baru di luar yang sudah ada.
- Tidak pindah ke framework (tetap HTML statis dari Python + Plotly).
- Tidak ada mode gelap (grafik dirancang untuk latar terang).
- Tidak meniru filter dashboard. Eksplorasi tetap di Data Studio.

## Anti-tujuan (gagal walaupun "jalan")

- Ada angka yang berbeda dari dashboard.
- Efek dekoratif yang mengganggu baca (gradien, animasi berlebihan).
- Tata letak rusak atau ada scroll horizontal di HP.
- Tautan `#metode` (dipakai tombol "Metode ↗" di dashboard) hilang.

## Pendekatan yang dipertimbangkan

| Pendekatan | Kelebihan | Kekurangan | Keputusan |
|---|---|---|---|
| Cerita per bab | Cocok untuk dibaca sekilas, tidak menduplikasi dashboard, perubahan kode paling terarah | Kurang "wah" dibanding aplikasi | **Dipilih Faiz** |
| Dashboard bento | Paling interaktif | Menduplikasi Data Studio, HTML lebih besar, prediksi hanya ada untuk 3 deret | Tidak |
| Studi kasus | Menonjolkan proses dan skill | Isinya mirip README; temuan jadi kecil | Tidak, tapi bagian "Cara dibuat" diambil darinya |

Masukan ui-ux-pro-max yang dipakai: pola *scroll storytelling* dengan penanda posisi baca, kartu modular untuk ringkasan, animasi halus yang menghormati *reduced motion*, dan checklist kualitas (kontras 4.5:1, fokus keyboard terlihat, uji 375/768/1440). Palet ungu dan font Fira dari rekomendasinya tidak dipakai: palet proyek (`src/style.py`) sudah divalidasi dan dipakai di README serta dashboard.

## Desain

**Header** (gelap `#0e1621`, polos tanpa gradien, sama dengan header dashboard)
- Judul, satu kalimat untuk siapa halaman ini, subjudul potongan "21 bahan pokok · 5 kota · 3 Jan 2022 – 1 Des 2026 · PIHPS Bank Indonesia", pil **Data per …** di kanan.
- Tombol: Buka dashboard (utama), Kode di GitHub.
- **4 kartu temuan**, masing-masing angka besar + baris pembanding, dan bisa diklik ke babnya:
  1. CV tertinggi: `31%`, "cabai rawit merah · peringkat 1 dari 21" (`v_commodity_summary`)
  2. Musim termahal: `+39%`, "cabai rawit merah · Maret vs tren 12 bulan"
  3. Lebaran: `+4%`, "daging ayam ras · naik 5 dari 5 tahun · +2% s.d. +7%" (`v_event_summary`, median). Komoditas dipilih dari yang naik setiap tahun dengan kenaikan terkecil paling besar; kalau seri, yang mediannya lebih tinggi.
  4. Pasar modern: `+74%`, "cabai merah keriting · vs pasar tradisional"

**Tata letak isi**
- Desktop (≥ 1100 px): daftar isi menempel di kiri (nomor + nama bab, bab yang sedang dibaca disorot), isi di kanan.
- Di bawah 1100 px: daftar isi jadi bar horizontal menempel di atas (seperti sekarang), juga dengan sorotan bab aktif.
- Latar halaman `#f3f2ef`, kartu putih dengan garis `#e4e3de`, sudut 12 px, tanpa bayangan tebal (sama dengan dashboard). Font Inter, angka *tabular*.

**Bab** (urutan dan anchor tetap): 01 Harga terkini, 02 Gejolak, 03 Musim, 04 Tren, 05 Lebaran & Natal, 06 Lokasi, 07 Prediksi, **08 Cara dibuat** (baru), lalu footer Metode & keterbatasan (`#metode`).

**Perubahan grafik**
- Perubahan 30 hari: oranye/biru hanya kalau |perubahan| ≥ 5%, selain itu abu-abu.
- CV: batang abu-abu, biru kalau CV rata-rata ≥ 20%. Titik per tahun tetap.
- Lebaran & Natal: berlian = **median** (bukan rata-rata), diurutkan menurut median, berwarna oranye/biru hanya kalau ≥ ±5%. Hover: median, naik X dari N tahun, rentang.
- Grafik lain (musim, tren, kota, pasar, prediksi, akurasi model) tetap, hanya ikut tema baru.

**Bab 08 Cara dibuat**: alur dalam HTML/CSS (bukan gambar): PIHPS → Python (`src/ingest.py`) → PostgreSQL Neon (star schema) → SQL (`sql/04`, view `sql/05`) → Data Studio · halaman ini (Plotly) · prediksi (statsmodels). Tiap langkah diberi label skill dan tautan ke file di GitHub.

**Aksesibilitas dan gerak**: tautan "Langsung ke isi", fokus keyboard terlihat, kontras teks ≥ 4.5:1, animasi muncul halus (opacity + geser 12 px, ±350 ms) hanya kalau JS jalan dan pengguna tidak memilih *reduced motion*.

## Keputusan yang saya ambil (boleh dikoreksi)

- 4 kartu temuan di header sekaligus menjadi ringkasan temuan, bukan baris kartu terpisah, supaya tidak ada angka yang tampil dua kali.
- Angka Lebaran dan CV dibaca langsung dari `v_event_summary` dan `v_commodity_summary`, sama seperti grafik kota dan pasar yang sudah membaca `v_city_gap` dan `v_market_gap`.
- Persen di kartu dibulatkan tanpa desimal, sama dengan dashboard. Pemisah angka tetap gaya Indonesia (73.660; 4,9%).

## Diserahkan ke pembuat

Jarak, ukuran huruf, dan detail CSS lain; teks pengantar tiap bab (dipendekkan dari yang ada); isi `<details>` (dipindahkan dari paragraf yang sekarang).
