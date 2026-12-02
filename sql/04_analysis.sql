-- 04_analysis.sql
-- Pertanyaan analisis. Contoh pertama sudah dijawab sebagai acuan;
-- sisanya ditulis sendiri (boleh dengan bantuan Claude Code).

-- =====================================================================
-- Q1. Komoditas mana yang harganya paling tidak stabil?
--     Ukuran: coefficient of variation (CV) = simpangan baku / rata-rata.
--     CV dipakai, bukan simpangan baku saja, karena harga tiap komoditas beda skala
--     (cabai puluhan ribu, beras belasan ribu per kg).
-- =====================================================================
SELECT
    c.name                                              AS commodity,
    EXTRACT(YEAR FROM f.date)::int                      AS year,
    ROUND(AVG(f.price), 0)                              AS avg_price,
    ROUND(STDDEV_SAMP(f.price) / AVG(f.price) * 100, 1) AS cv_pct
FROM fact_daily_price f
JOIN dim_commodity   c USING (commodity_id)
JOIN dim_market_type m USING (market_type_id)
WHERE m.name = 'traditional'
GROUP BY c.name, EXTRACT(YEAR FROM f.date)
ORDER BY year, cv_pct DESC;

-- =====================================================================
-- Q2. Bulan apa harga biasanya paling tinggi dan paling rendah, per komoditas?
--     Petunjuk: rata-rata harga per bulan dibagi rata-rata tahunannya (indeks musiman),
--     supaya tren kenaikan jangka panjang tidak mengacaukan perbandingan.
-- =====================================================================
-- TODO


-- =====================================================================
-- Q3. Apakah harga naik menjelang Ramadan/Lebaran dan akhir tahun (Natal–Tahun Baru)?
--     Petunjuk: bandingkan rata-rata 4 minggu sebelum tanggal tersebut dengan
--     4 minggu sebelumnya. Tanggal Lebaran berubah tiap tahun, jadi buat tabel kecil
--     berisi tanggal Idulfitri 2022–2026.
-- =====================================================================
-- TODO


-- =====================================================================
-- Q4. Seberapa besar selisih harga pasar tradisional vs pasar modern?
--     Apakah selisihnya berubah saat harga sedang naik?
-- =====================================================================
-- TODO


-- =====================================================================
-- Q5. Kota mana di Jabodetabek yang paling mahal dan paling murah untuk tiap komoditas?
-- =====================================================================
-- TODO


-- =====================================================================
-- Q6. Kenaikan harga terbesar dalam 30 hari: kapan terjadi dan berapa persen?
--     Petunjuk: window function LAG atau self-join dengan selisih tanggal.
-- =====================================================================
-- TODO


-- =====================================================================
-- Temuan utama (isi dalam kalimat biasa setelah query di atas selesai)
-- 1.
-- 2.
-- 3.
-- =====================================================================
