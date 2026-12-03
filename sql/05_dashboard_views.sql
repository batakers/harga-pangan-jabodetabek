-- 05_dashboard_views.sql
-- View ringkasan untuk Looker Studio. Semua membaca v_daily_price (02_transform.sql), jadi data di
-- dq_exclusions otomatis tidak ikut.
--
-- Aturan desain:
-- - Dihitung per komoditas x kota x jenis pasar, supaya filter kota dan jenis pasar di dashboard
--   berfungsi. Kalau tidak difilter, Looker Studio merata-ratakan kelima kota (set agregasi ke AVG).
-- - Nama kolom sama di semua view (commodity, commodity_group, city, market_type, market_label), supaya satu
--   filter di Looker Studio bisa berlaku untuk semua grafik.
-- - DROP + CREATE (bukan CREATE OR REPLACE) supaya kolom boleh diubah. Dua view ringkasan di akhir
--   file (v_commodity_summary, v_event_summary) membaca view lain di file ini, jadi keduanya dibuang
--   lebih dulu di bawah; tanpa itu DROP view sumbernya ditolak PostgreSQL.
-- Dijalankan otomatis oleh python -m src.load_db.

DROP VIEW IF EXISTS v_event_summary;
DROP VIEW IF EXISTS v_commodity_summary;

-- ---------------------------------------------------------------------
-- Halaman 1: harga terakhir dan perubahan 30 hari.
-- Harga pembanding = harga pada tanggal terakhir yang berjarak 30-37 hari ke belakang (metode Q6).
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS v_latest_price;
CREATE VIEW v_latest_price AS
WITH series AS (
    SELECT
        commodity, commodity_group, unit, city, market_type, market_label, date, price,
        LAST_VALUE(date)  OVER w AS prev_date,
        LAST_VALUE(price) OVER w AS prev_price,
        ROW_NUMBER() OVER (PARTITION BY commodity, city, market_type ORDER BY date DESC) AS pos
    FROM v_daily_price
    WINDOW w AS (
        PARTITION BY commodity, city, market_type ORDER BY date
        RANGE BETWEEN INTERVAL '37 days' PRECEDING AND INTERVAL '30 days' PRECEDING
    )
)
SELECT
    commodity, commodity_group, unit, city, market_type, market_label,
    date                                        AS latest_date,
    price                                       AS latest_price,
    prev_date,
    prev_price,
    ROUND((price / prev_price - 1) * 100, 1)    AS change_30d_pct
FROM series
WHERE pos = 1;

-- ---------------------------------------------------------------------
-- Halaman 1: komoditas paling tidak stabil.
-- CV = simpangan baku / rata-rata harga dalam setahun (metode Q1), tapi per kota. Q1 menggabungkan
-- 5 kota sekaligus, jadi angkanya sedikit lebih tinggi (ikut memuat beda harga antarkota).
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS v_volatility_yearly;
CREATE VIEW v_volatility_yearly AS
SELECT
    commodity, commodity_group, city, market_type, market_label,
    EXTRACT(YEAR FROM date)::int                        AS year,
    COUNT(*)                                            AS n_days,
    ROUND(AVG(price), 0)                                AS avg_price,
    ROUND(STDDEV_SAMP(price) / AVG(price) * 100, 1)     AS cv_pct
FROM v_daily_price
GROUP BY commodity, commodity_group, city, market_type, market_label, EXTRACT(YEAR FROM date);

-- ---------------------------------------------------------------------
-- Halaman 2: indeks musiman per bulan (metode Q2: harga bulanan / moving average terpusat 2x12).
-- Moving average 2x12 = rata-rata dua jendela 12 bulan yang bergeser satu bulan. Jendelanya
-- memakai RANGE (jarak tanggal), bukan baris, karena beberapa deret punya bulan kosong
-- (mis. beras bawah, pasar modern Bekasi). Bulan terakhir (belum lengkap) dibuang.
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS v_seasonal_index;
CREATE VIEW v_seasonal_index AS
WITH monthly AS (
    SELECT
        commodity, commodity_group, city, market_type, market_label,
        DATE_TRUNC('month', date)::date AS month_start,
        AVG(price)                      AS avg_price
    FROM v_daily_price
    WHERE date < DATE_TRUNC('month', (SELECT MAX(date) FROM v_daily_price))
    GROUP BY commodity, commodity_group, city, market_type, market_label, DATE_TRUNC('month', date)
),
trend AS (
    SELECT
        *,
        (AVG(avg_price) OVER w_a + AVG(avg_price) OVER w_b) / 2   AS trend_price,
        COUNT(*) OVER w_a                                          AS n_a,
        COUNT(*) OVER w_b                                          AS n_b
    FROM monthly
    WINDOW w   AS (PARTITION BY commodity, city, market_type ORDER BY month_start),
           w_a AS (w RANGE BETWEEN INTERVAL '6 months' PRECEDING AND INTERVAL '5 months' FOLLOWING),
           w_b AS (w RANGE BETWEEN INTERVAL '5 months' PRECEDING AND INTERVAL '6 months' FOLLOWING)
),
seasonal AS (
    SELECT
        commodity, commodity_group, city, market_type, market_label,
        EXTRACT(MONTH FROM month_start)::int    AS month,
        AVG(avg_price / trend_price)            AS raw_index,
        COUNT(*)                                AS n_years
    FROM trend
    WHERE n_a = 12 AND n_b = 12
    GROUP BY commodity, commodity_group, city, market_type, market_label, EXTRACT(MONTH FROM month_start)
),
complete_series AS (
    -- Hanya deret yang punya indeks untuk ke-12 bulan, supaya skala ulang ke rata-rata 100 adil.
    SELECT
        *,
        COUNT(*) OVER (PARTITION BY commodity, city, market_type)         AS n_months,
        AVG(raw_index) OVER (PARTITION BY commodity, city, market_type)   AS mean_index
    FROM seasonal
)
SELECT
    commodity, commodity_group, city, market_type, market_label,
    month,
    LPAD(month::text, 2, '0') || ' '
        || (ARRAY['Jan','Feb','Mar','Apr','Mei','Jun','Jul','Agu','Sep','Okt','Nov','Des'])[month]
                                                AS month_label,
    ROUND(raw_index / mean_index * 100, 1)      AS seasonal_index,
    n_years
FROM complete_series
WHERE n_months = 12;

-- ---------------------------------------------------------------------
-- Halaman 2: perubahan harga menjelang Lebaran dan Natal (metode Q3), per kota dan per tahun.
-- 28 hari menjelang acara dibanding 28 hari sebelumnya. Tanggal acara dari ref_event.
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS v_event_effect;
CREATE VIEW v_event_effect AS
WITH windows AS (
    SELECT
        e.event, e.year, e.event_date,
        d.commodity, d.commodity_group, d.city, d.market_type, d.market_label,
        AVG(d.price) FILTER (WHERE d.date <  e.event_date - 28) AS avg_before,
        AVG(d.price) FILTER (WHERE d.date >= e.event_date - 28) AS avg_run_up
    FROM ref_event e
    JOIN v_daily_price d ON d.date BETWEEN e.event_date - 56 AND e.event_date - 1
    GROUP BY e.event, e.year, e.event_date, d.commodity, d.commodity_group, d.city, d.market_type, d.market_label
)
SELECT
    CASE event WHEN 'lebaran' THEN 'Menjelang Lebaran' ELSE 'Menjelang Natal' END AS event_label,
    year, event_date,
    commodity, commodity_group, city, market_type, market_label,
    ROUND(avg_before, 0)                            AS avg_before,
    ROUND(avg_run_up, 0)                            AS avg_run_up,
    ROUND((avg_run_up / avg_before - 1) * 100, 1)   AS change_pct
FROM windows
WHERE avg_before IS NOT NULL
  AND avg_run_up IS NOT NULL;

-- ---------------------------------------------------------------------
-- Halaman 3: selisih harga pasar modern vs tradisional (metode Q4, bagian median keseluruhan).
-- Pasangan harga di tanggal, komoditas, dan kota yang sama; selisih = modern / tradisional - 1.
-- Satu baris per komoditas (5 kota digabung), jadi angkanya sama dengan Q4 dan halaman web.
-- Tidak dihitung per kota supaya dashboard tidak merata-ratakan median (rata-rata 5 median
-- bukan median gabungan). Minyak Goreng Curah tidak muncul karena tidak dijual di pasar modern.
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS v_market_gap;
CREATE VIEW v_market_gap AS
WITH paired AS (
    SELECT
        date, commodity, commodity_group, city,
        MAX(price) FILTER (WHERE market_type = 'traditional') AS traditional_price,
        MAX(price) FILTER (WHERE market_type = 'modern')      AS modern_price
    FROM v_daily_price
    GROUP BY date, commodity, commodity_group, city
)
SELECT
    commodity, commodity_group,
    COUNT(*)                                                                         AS n_pairs,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY modern_price / traditional_price) * 100 - 100
                                                                                     AS median_gap_pct,
    ROUND(AVG((modern_price > traditional_price)::int) * 100, 0)                     AS share_modern_higher
FROM paired
WHERE traditional_price IS NOT NULL
  AND modern_price IS NOT NULL
GROUP BY commodity, commodity_group;

-- ---------------------------------------------------------------------
-- Halaman 3: kota mana yang lebih mahal (metode Q5). Harga relatif = harga kota / rata-rata 5 kota
-- di hari yang sama, hanya hari ketika kelima kota punya harga, pasar tradisional saja.
-- median_rel_pct = +8 artinya biasanya 8 persen di atas rata-rata Jabodetabek.
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS v_city_gap;
CREATE VIEW v_city_gap AS
WITH relative AS (
    SELECT
        date, commodity, commodity_group, city,
        price / AVG(price) OVER (PARTITION BY commodity, date) AS rel_price,
        COUNT(*) OVER (PARTITION BY commodity, date)            AS n_cities
    FROM v_daily_price
    WHERE market_type = 'traditional'
)
SELECT
    commodity, commodity_group, city,
    COUNT(*)                                                                    AS n_days,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY rel_price) * 100 - 100          AS median_rel_pct
FROM relative
WHERE n_cities = 5
GROUP BY commodity, commodity_group, city;

-- ---------------------------------------------------------------------
-- Kartu halaman 2 dan header: ringkasan per komoditas x jenis pasar (5 kota digabung).
-- avg_cv_pct = rata-rata CV per kota per tahun, sama dengan grafik CV halaman 1 tanpa filter kota.
-- cv_rank memberi pembanding untuk angka CV ("peringkat 1 dari 21"), dan data_date_label menampilkan
-- tanggal data terakhir di header supaya tidak perlu ditulis manual.
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS v_commodity_summary;
CREATE VIEW v_commodity_summary AS
WITH cv AS (
    SELECT commodity, commodity_group, market_type, market_label,
           AVG(cv_pct) AS avg_cv_pct
    FROM v_volatility_yearly
    GROUP BY commodity, commodity_group, market_type, market_label
),
ranked AS (
    SELECT
        *,
        RANK() OVER (PARTITION BY market_type ORDER BY avg_cv_pct DESC) AS cv_rank,
        COUNT(*) OVER (PARTITION BY market_type)                        AS n_commodities
    FROM cv
),
last_date AS (
    SELECT MAX(date) AS data_date FROM v_daily_price
)
SELECT
    r.commodity, r.commodity_group, r.market_type, r.market_label,
    -- Tidak dibulatkan di sini: dashboard dan web membulatkan sekali saat menampilkan. Membulatkan
    -- dua kali bisa mengubah angka (2,47 -> 2,5 -> "3%", padahal seharusnya "2%").
    r.avg_cv_pct                                                    AS avg_cv_pct,
    r.cv_rank,
    r.n_commodities,
    'peringkat ' || r.cv_rank || ' dari ' || r.n_commodities        AS cv_rank_label,
    l.data_date,
    'Data per ' || EXTRACT(DAY FROM l.data_date)::int || ' '
        || (ARRAY['Jan','Feb','Mar','Apr','Mei','Jun','Jul','Agu','Sep','Okt','Nov','Des'])
           [EXTRACT(MONTH FROM l.data_date)::int]
        || ' ' || EXTRACT(YEAR FROM l.data_date)::int               AS data_date_label
FROM ranked r
CROSS JOIN last_date l;

-- ---------------------------------------------------------------------
-- Kartu Lebaran/Natal halaman 2: ringkasan per komoditas x jenis pasar x momen (5 kota digabung).
-- Rata-rata per tahun saja bisa menyesatkan: cabai rawit merah menjelang Lebaran turun ~30% di
-- 2022-2024 lalu naik ~25-32% di 2025-2026, rata-ratanya -8% ("turun sedikit"). Jadi kartu memakai
-- median ditambah berapa tahun harga naik dan rentangnya (aturan "konsisten" yang sama dengan
-- halaman web). Perubahan per tahun = rata-rata 5 kota (metode Q3).
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS v_event_summary;
CREATE VIEW v_event_summary AS
WITH yearly AS (
    SELECT event_label, year, commodity, commodity_group, market_type, market_label,
           AVG(change_pct) AS change_pct
    FROM v_event_effect
    GROUP BY event_label, year, commodity, commodity_group, market_type, market_label
),
summary AS (
    SELECT
        event_label, commodity, commodity_group, market_type, market_label,
        COUNT(*)                                                                      AS n_years,
        COUNT(*) FILTER (WHERE change_pct > 0)                                        AS n_up,
        -- median tidak dibulatkan (alasannya sama dengan avg_cv_pct di v_commodity_summary)
        (PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY change_pct))::numeric           AS median_change_pct,
        ROUND(MIN(change_pct), 0)                                                     AS min_change_pct,
        ROUND(MAX(change_pct), 0)                                                     AS max_change_pct
    FROM yearly
    GROUP BY event_label, commodity, commodity_group, market_type, market_label
)
SELECT
    *,
    -- Contoh: "naik 2 dari 5 tahun · −34% s.d. +32%" (tanda minus tipografis, plus eksplisit)
    'naik ' || n_up || ' dari ' || n_years || ' tahun · '
        || REPLACE(CASE WHEN min_change_pct > 0 THEN '+' ELSE '' END || min_change_pct::int, '-', '−')
        || '% s.d. '
        || REPLACE(CASE WHEN max_change_pct > 0 THEN '+' ELSE '' END || max_change_pct::int, '-', '−')
        || '%'                                                                        AS summary_label
FROM summary;
