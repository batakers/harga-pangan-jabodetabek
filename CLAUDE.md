# CLAUDE.md — Proyek Harga Pangan Jabodetabek

## Tentang proyek ini

Proyek portofolio Data Science milik Faiz (mahasiswa S1 Informatika). Targetnya magang/kerja sebagai Data Scientist, jadi proyek ini harus menunjukkan: **SQL, Python (pandas), dashboard, dan forecasting** dengan data nyata Indonesia.

- Pertanyaan bisnis, alur data, dan struktur folder: `README.md`
- Rencana kerja dan checklist: `docs/RENCANA.md` — **baca ini dulu untuk tahu posisi pekerjaan saat ini**
- Cara mengambil data: `docs/SUMBER-DATA.md`

## Cara bekerja dengan Faiz

- Komunikasi dalam **Bahasa Indonesia**; istilah teknis tetap dalam bahasa Inggris.
- Ini proyek belajar yang akan ditanyakan saat interview. Jelaskan setiap keputusan penting secara singkat (kenapa memilih cara ini, apa alternatifnya), supaya Faiz bisa menjelaskannya sendiri. Jangan diam-diam mengerjakan semuanya sekaligus.
- Untuk analisis SQL di `sql/04_analysis.sql`: bantu Faiz menulis query-nya, beri petunjuk dan review, jangan langsung menulis semua jawaban kecuali diminta.
- Setelah menyelesaikan satu item di `docs/RENCANA.md`, centang item itu dan beri tahu Faiz langkah berikutnya.
- Jujur soal hasil: kalau model forecasting tidak lebih baik dari baseline, tulis apa adanya.

## Aturan kode dan data

- Nama kolom, tabel, fungsi, dan variabel dalam **bahasa Inggris** (`snake_case`). Komentar dan docstring boleh Bahasa Indonesia.
- Kontrak data rapi (output `src/ingest.py`, input `src/load_db.py`) ada di docstring `src/ingest.py`. Jangan ubah kolomnya tanpa memperbarui `sql/01_schema.sql` dan `src/load_db.py`.
- `data/raw/` berisi file asli dari sumber. **Jangan pernah mengedit file di sana.** Semua pembersihan dilakukan lewat script.
- Setiap unduhan dicatat di `data/raw/CATATAN_UNDUHAN.md`.
- Logika yang dipakai ulang dipindah dari notebook ke `src/`. Notebook hanya untuk eksplorasi.
- File SQL diberi nomor sesuai urutan jalan (`01_`, `02_`, ...). Semua SQL ditulis untuk **PostgreSQL**.
- Jangan pernah commit `.env` atau menulis kredensial database di kode.
- Jalankan script sebagai modul dari root proyek: `python -m src.ingest`, `python -m src.load_db`.

## Lingkungan

- OS: Windows. Gunakan perintah PowerShell saat memberi instruksi ke Faiz.
- Python virtual env di `.venv` (lihat bagian "Cara menjalankan" di `README.md`).
- Database: PostgreSQL. Rencananya Neon (cloud) supaya bisa dihubungkan ke Looker Studio. Connection string di `.env` sebagai `DATABASE_URL`.
- Git belum di-init. Lakukan `git init` di langkah pertama Minggu 1, lalu commit setiap kali satu milestone selesai.
