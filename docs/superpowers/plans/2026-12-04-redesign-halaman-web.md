# Redesign halaman web: rencana implementasi

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Membangun ulang `site/index.html` dengan susunan "cerita per bab" dan angka yang sama persis dengan dashboard.

**Architecture:** `src/build_site.py` tetap membaca Neon, membuat grafik Plotly, lalu mengisi template. Template HTML dipindah dari string `PAGE` di dalam `build_site.py` ke file sendiri, `src/site_template.html` (dibaca dengan `string.Template`), supaya HTML/CSS bisa diedit terpisah dari logika data. Angka Lebaran dan CV dibaca dari view dashboard (`v_event_summary`, `v_commodity_summary`).

**Tech Stack:** Python 3.12, pandas, SQLAlchemy, Plotly (plotly.js dari CDN), HTML/CSS/JS polos.

**Spec:** `docs/superpowers/specs/2026-12-04-redesign-halaman-web-design.md`

## Global Constraints

- Palet dari `src/style.py`: biru `#2a78d6`, oranye `#eb6834`; teks naik `#c4501f`; abu-abu batang `#c9c8c3`; latar `#f3f2ef`; garis `#e4e3de`; header `#0e1621`; sudut kartu 12 px. Font Inter.
- Warna naik/turun hanya kalau |nilai| ≥ 5 (poin persen). CV disorot kalau ≥ 20.
- Anchor tetap: `#terkini #gejolak #musim #tren #lebaran #lokasi #prediksi #metode`; baru: `#cara`.
- Pemisah angka Indonesia (73.660; 4,9%), tanda minus `−`.
- Tidak ada dependensi baru. Proyek belum punya framework test, jadi verifikasi = build + skrip pemeriksa + screenshot.

## Review Focus

1. Lebar 375 px: daftar isi horizontal tidak membuat seluruh halaman scroll ke samping; kartu temuan 1–2 kolom.
2. JS mati atau *reduced motion*: semua isi tetap terlihat (animasi hanya ditambahkan lewat kelas dari JS).
3. Data diperbarui dan tidak ada komoditas yang naik setiap tahun menjelang Lebaran: kartu ke-3 tidak boleh error (pakai komoditas dengan `n_up / n_years` tertinggi).
4. Tautan "Metode ↗" dari dashboard (`#metode`) mendarat di judul Metode, tidak tertutup bar menempel.
5. Dropdown komoditas dan tombol Lebaran/Natal tetap jalan setelah urutan berlian berganti ke median.

---

### Task 1: Data dan kartu temuan dari view dashboard

**Files:** Modify `src/build_site.py` (query, `load_data`, `_kpis`)

**Interfaces:**
- Produces: `data["event_summary"]` (kolom `event_label, commodity, short, n_years, n_up, median_change_pct, min_change_pct, max_change_pct, summary_label`), `data["cv_summary"]` (kolom `commodity, short, avg_cv_pct, cv_rank_label, data_date_label`), `_kpis(data) -> dict[str, str]` dengan kunci `kpi{1..4}_num`, `kpi{1..4}_title`, `kpi{1..4}_sub`, plus `data_date_label`.

- [ ] Tambah `Q_EVENT_SUMMARY` dan `Q_CV_SUMMARY` (keduanya `WHERE market_type = 'traditional'`), daftarkan di `load_data`.
- [ ] `_kpis`: kartu 1 = baris `cv_rank` 1 (`31%`, sub "cabai rawit merah · peringkat 1 dari 21"); kartu 2 = musim (logika lama); kartu 3 = Lebaran: urutkan `(n_up/n_years desc, min_change_pct desc, median_change_pct desc)`, ambil baris pertama, angka = median tanpa desimal bertanda, sub = `short.lower() + " · " + summary_label`; kartu 4 = pasar (logika lama), bulat tanpa desimal.
- [ ] Verifikasi: `python -c` yang memanggil `load_data()` + `_kpis()` mencetak `31%`, `+39%`, `+4%`, `+74%` dan sub kartu 3 `daging ayam ras · naik 5 dari 5 tahun · +2% s.d. +7%`.

### Task 2: Grafik mengikuti aturan warna dan median

**Files:** Modify `src/build_site.py` (`fig_change`, `fig_volatility`, `fig_events`, `build`)

**Interfaces:**
- Consumes: `data["event_summary"]` dari Task 1.
- Produces: `fig_events(effect: DataFrame, summary: DataFrame) -> tuple[Figure, dict[str, list[str]]]` (urutan kategori per acara menurut median).

- [ ] Konstanta `CHANGE_THRESHOLD = 5.0`, `CV_HIGHLIGHT = 20.0`, `MUTED = "#c9c8c3"`, dan helper `_change_color(v) -> str` (oranye ≥ 5, biru ≤ −5, selain itu `MUTED`).
- [ ] `fig_change` dan `fig_market` memakai `_change_color`; `fig_volatility`: batang `MUTED`, biru kalau rata-rata ≥ 20.
- [ ] `fig_events`: berlian = `median_change_pct`, warna `_change_color`, legenda "Median", hover "Median: +x% · naik a dari b tahun · min s.d. maks".
- [ ] Verifikasi: build, lalu di HTML hasil tidak ada lagi string `"Rata-rata"` pada trace Lebaran, dan warna batang bawang merah (+11,7%) oranye, beras medium I (+0,1%) abu-abu.

### Task 3: Template baru

**Files:** Create `src/site_template.html`; Modify `src/build_site.py` (hapus `PAGE`, baca template, tambah nilai baru)

**Interfaces:**
- Consumes: kunci dari Task 1 dan `fig_*` dari Task 2.

- [ ] Header gelap polos: judul, satu kalimat, subjudul potongan, pil `$data_date_label`, tombol dashboard + GitHub, 4 kartu `<a href="#…">` (angka, judul, sub).
- [ ] Badan: `.layout` grid `220px 1fr` di ≥ 1100 px dengan `<nav class="toc">` menempel (sorotan bab aktif lewat IntersectionObserver, `aria-current`); di bawah 1100 px nav horizontal menempel di atas dengan `overflow-x: auto` hanya di dalam nav.
- [ ] Bab 01–07: nomor, judul, 1–2 kalimat, kartu grafik, `<details class="more"><summary>Catatan</summary>…</details>` untuk teks panjang yang dipindah.
- [ ] Bab 08 `#cara`: 5 langkah alur dengan label skill dan tautan file GitHub (`src/ingest.py`, `sql/01_schema.sql`, `sql/04_analysis.sql`, `sql/05_dashboard_views.sql`, `src/forecast.py`, `src/build_site.py`).
- [ ] Footer `#metode` (Metode + Keterbatasan), `scroll-margin-top` cukup untuk bar menempel.
- [ ] A11y/gerak: tautan "Langsung ke isi", `:focus-visible` terlihat, `font-variant-numeric: tabular-nums` untuk angka, kelas `.reveal` hanya dipasang oleh JS dan tidak dipasang kalau `prefers-reduced-motion: reduce`.

### Task 4: QA

- [ ] `python -m src.build_site` berhasil.
- [ ] Skrip pemeriksa (scratchpad): semua anchor ada sekali, `$` tidak tersisa, angka kartu = SQL.
- [ ] Screenshot 1440, 768, 375; cek tidak ada scroll horizontal (`document.documentElement.scrollWidth <= innerWidth`), konsol tanpa error, dropdown dan tombol Lebaran/Natal berfungsi, `#metode` mendarat benar.

### Task 5: Dokumen dan commit

- [ ] Perbarui docstring `build_site.py`, centang item di `docs/RENCANA.md`, sebut di `dashboard/README.md` bahwa web membaca `v_event_summary`/`v_commodity_summary`.
- [ ] Commit (tanpa `.claude/`), pindai kredensial, lalu tanya Faiz soal push (push memicu deploy Pages karena `site/` berubah).
