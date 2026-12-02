-- 03_quality_checks.sql
-- Jalankan setelah load. Catat temuannya di docs atau README (bagian keterbatasan data).

-- 1. Jumlah baris dan rentang tanggal per deret waktu
SELECT
    c.name  AS commodity,
    r.province,
    r.city,
    m.name  AS market_type,
    COUNT(*)    AS n_days,
    MIN(f.date) AS first_date,
    MAX(f.date) AS last_date
FROM fact_daily_price f
JOIN dim_commodity   c USING (commodity_id)
JOIN dim_region      r USING (region_id)
JOIN dim_market_type m USING (market_type_id)
GROUP BY c.name, r.province, r.city, m.name
ORDER BY commodity, province, city, market_type;

-- 2. Hari kerja (Senin–Jumat) yang tidak punya data, per deret waktu.
--    PIHPS hanya mencatat di hari kerja; sisa yang kosong kemungkinan hari libur nasional atau data hilang.
WITH series AS (
    SELECT commodity_id, region_id, market_type_id, MIN(date) AS d0, MAX(date) AS d1
    FROM fact_daily_price
    GROUP BY commodity_id, region_id, market_type_id
),
expected AS (
    SELECT s.commodity_id, s.region_id, s.market_type_id, d::date AS date
    FROM series s
    CROSS JOIN LATERAL generate_series(s.d0, s.d1, interval '1 day') AS d
    WHERE EXTRACT(ISODOW FROM d) <= 5
)
SELECT
    c.name AS commodity, r.city, m.name AS market_type,
    COUNT(*) AS missing_weekdays
FROM expected e
LEFT JOIN fact_daily_price f USING (commodity_id, region_id, market_type_id, date)
JOIN dim_commodity   c ON c.commodity_id = e.commodity_id
JOIN dim_region      r ON r.region_id = e.region_id
JOIN dim_market_type m ON m.market_type_id = e.market_type_id
WHERE f.price IS NULL
GROUP BY c.name, r.city, m.name
ORDER BY missing_weekdays DESC;

-- 3. Lonjakan harian yang mencurigakan (berubah lebih dari 50% dari data sebelumnya).
--    Bisa jadi kejadian nyata, bisa juga salah input. Periksa satu per satu sebelum dibuang.
WITH ordered AS (
    SELECT
        f.*,
        LAG(f.price) OVER (
            PARTITION BY commodity_id, region_id, market_type_id ORDER BY date
        ) AS prev_price
    FROM fact_daily_price f
)
SELECT
    c.name AS commodity, r.city, m.name AS market_type,
    o.date, o.prev_price, o.price,
    ROUND((o.price - o.prev_price) / o.prev_price * 100, 1) AS pct_change
FROM ordered o
JOIN dim_commodity   c USING (commodity_id)
JOIN dim_region      r USING (region_id)
JOIN dim_market_type m USING (market_type_id)
WHERE o.prev_price IS NOT NULL
  AND ABS(o.price - o.prev_price) / o.prev_price > 0.5
ORDER BY ABS(o.price - o.prev_price) / o.prev_price DESC;

-- 4. Baris staging yang tidak masuk ke fact (harga kosong atau nol)
SELECT commodity, province, city, market_type, COUNT(*) AS n_rows
FROM stg_food_prices
WHERE price IS NULL OR price <= 0
GROUP BY commodity, province, city, market_type
ORDER BY n_rows DESC;

-- 5. Duplikat di staging: kombinasi tanggal x komoditas x wilayah x jenis pasar yang muncul lebih dari sekali.
--    Di fact_daily_price tidak mungkin ada duplikat karena PRIMARY KEY. Hasil yang diharapkan: 0 baris.
SELECT date, commodity, province, city, market_type, COUNT(*) AS n_rows
FROM stg_food_prices
GROUP BY date, commodity, province, city, market_type
HAVING COUNT(*) > 1
ORDER BY n_rows DESC;
