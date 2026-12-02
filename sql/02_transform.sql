-- 02_transform.sql
-- Memindahkan data dari stg_food_prices ke star schema. Aman dijalankan berulang kali:
-- dimensi baru ditambahkan, harga yang sudah ada diperbarui.

INSERT INTO dim_commodity (name, unit)
SELECT DISTINCT ON (commodity) commodity, unit
FROM stg_food_prices
ORDER BY commodity, unit
ON CONFLICT (name) DO NOTHING;

INSERT INTO dim_region (province, city)
SELECT DISTINCT province, COALESCE(city, '(province-level)')
FROM stg_food_prices
ON CONFLICT (province, city) DO NOTHING;

INSERT INTO dim_market_type (name)
SELECT DISTINCT market_type
FROM stg_food_prices
ON CONFLICT (name) DO NOTHING;

-- Kalau satu kota punya beberapa pasar, harganya dirata-ratakan per hari.
INSERT INTO fact_daily_price (date, commodity_id, region_id, market_type_id, price)
SELECT
    s.date,
    c.commodity_id,
    r.region_id,
    m.market_type_id,
    ROUND(AVG(s.price), 2) AS price
FROM stg_food_prices AS s
JOIN dim_commodity   AS c ON c.name = s.commodity
JOIN dim_region      AS r ON r.province = s.province
                         AND r.city = COALESCE(s.city, '(province-level)')
JOIN dim_market_type AS m ON m.name = s.market_type
WHERE s.price > 0
GROUP BY s.date, c.commodity_id, r.region_id, m.market_type_id
ON CONFLICT (date, commodity_id, region_id, market_type_id)
DO UPDATE SET price = EXCLUDED.price;
