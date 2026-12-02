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
--     Metode: indeks musiman = harga bulanan / tren, tren = moving average terpusat 2x12
--     (dekomposisi klasik, sama dengan statsmodels seasonal_decompose). Pasar tradisional saja.
--
--     Kenapa bukan "harga bulanan / rata-rata tahun yang sama" (petunjuk awal)? Sudah dicoba,
--     hasilnya menyesatkan: harga beras naik di dalam setiap tahun (Des/Jan = 1,02-1,12), jadi
--     Desember selalu terlihat "mahal" dan Januari "murah" padahal itu tren, bukan musim.
--     Dengan moving average, puncak beras pindah ke Maret dan besarnya hanya sekitar 2 poin.
-- =====================================================================
-- 1. Rata-rata harga per komoditas per bulan, 5 kota digabung.
--    Desember 2026 dibuang karena baru berisi 1 hari.
WITH monthly AS (
    SELECT
        c.name                              AS commodity,
        DATE_TRUNC('month', f.date)::date   AS month_start,
        AVG(f.price)                        AS avg_price
    FROM fact_daily_price f
    JOIN dim_commodity   c USING (commodity_id)
    JOIN dim_market_type m USING (market_type_id)
    WHERE m.name = 'traditional'
      AND f.date < DATE '2026-12-01'
    GROUP BY c.name, DATE_TRUNC('month', f.date)
),
-- 2. Tren = moving average terpusat 2x12: rata-rata 13 bulan (6 sebelum s.d. 6 sesudah),
--    dengan bulan paling ujung diberi bobot setengah. Pola musiman ikut "terhapus" di sini
--    karena setiap bulan kalender terwakili tepat satu kali.
trend AS (
    SELECT
        commodity,
        month_start,
        avg_price,
        (SUM(avg_price) OVER w13
            - 0.5 * LAG(avg_price, 6)  OVER w
            - 0.5 * LEAD(avg_price, 6) OVER w) / 12  AS trend_price,
        COUNT(*) OVER w13                             AS n_window
    FROM monthly
    WINDOW w   AS (PARTITION BY commodity ORDER BY month_start),
           w13 AS (w ROWS BETWEEN 6 PRECEDING AND 6 FOLLOWING)
),
-- 3. Rasio harga terhadap tren. > 1 = lebih mahal dari biasanya di sekitar waktu itu.
--    Hanya bulan yang jendela 13 bulannya lengkap (Jul 2022 s.d. Mei 2026).
ratios AS (
    SELECT
        commodity,
        EXTRACT(MONTH FROM month_start)::int AS month,
        avg_price / trend_price              AS ratio
    FROM trend
    WHERE n_window = 13
),
-- 4. Rata-rata rasio per bulan kalender = indeks musiman.
--    years_above/below = di berapa tahun bulan itu memang di atas/bawah tren (cek "biasanya").
seasonal AS (
    SELECT
        commodity,
        month,
        AVG(ratio)                          AS raw_index,
        COUNT(*) FILTER (WHERE ratio > 1)   AS years_above,
        COUNT(*) FILTER (WHERE ratio < 1)   AS years_below,
        COUNT(*)                            AS n_years
    FROM ratios
    GROUP BY commodity, month
),
-- 5. Skala ulang supaya rata-rata 12 indeks = 100, lalu urutkan bulan per komoditas.
ranked AS (
    SELECT
        *,
        raw_index / AVG(raw_index) OVER (PARTITION BY commodity) * 100              AS seasonal_index,
        ROW_NUMBER() OVER (PARTITION BY commodity ORDER BY raw_index DESC)          AS pos_high,
        ROW_NUMBER() OVER (PARTITION BY commodity ORDER BY raw_index ASC)           AS pos_low
    FROM seasonal
)
SELECT
    h.commodity,
    TO_CHAR(MAKE_DATE(2000, h.month, 1), 'Mon')    AS peak_month,
    ROUND(h.seasonal_index, 1)                      AS peak_index,
    h.years_above || '/' || h.n_years               AS peak_years_above_trend,
    TO_CHAR(MAKE_DATE(2000, l.month, 1), 'Mon')    AS low_month,
    ROUND(l.seasonal_index, 1)                      AS low_index,
    l.years_below || '/' || l.n_years               AS low_years_below_trend,
    ROUND(h.seasonal_index - l.seasonal_index, 1)   AS range_points
FROM ranked h
JOIN ranked l ON l.commodity = h.commodity AND l.pos_low = 1
WHERE h.pos_high = 1
ORDER BY range_points DESC;

-- Jawaban Q2 (dijalankan 3 Des 2026): cabai dan bawang merah paling musiman, mahal di awal tahun
-- (Jan-Apr, musim hujan) dan murah di Sep-Okt; misalnya cabai rawit merah di Maret sekitar 39 persen
-- di atas tren dan di September 23 persen di bawahnya (pola bawang merah Apr/Sep muncul di 4 dari
-- 4 tahun), sedangkan beras, gula, daging, dan minyak goreng hampir tidak musiman (selisih
-- puncak-lembah 2-5 poin). Catatan: Lebaran 2023-2025 jatuh di akhir Maret-April, jadi sebagian
-- puncak Maret-April bisa jadi efek Ramadan/Lebaran, bukan cuaca; dipisahkan di Q3.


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
