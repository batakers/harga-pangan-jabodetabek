-- 05_dashboard_views.sql
-- View datar (tanpa join) untuk Looker Studio. Dashboard tool paling mudah
-- membaca satu tabel lebar seperti ini.

CREATE OR REPLACE VIEW v_daily_price AS
SELECT
    f.date,
    c.name         AS commodity,
    c.unit,
    r.province,
    r.city,
    m.name         AS market_type,
    f.price
FROM fact_daily_price f
JOIN dim_commodity   c USING (commodity_id)
JOIN dim_region      r USING (region_id)
JOIN dim_market_type m USING (market_type_id);

-- TODO (Minggu 3): view ringkasan untuk halaman 1 dashboard, misalnya
-- harga terakhir per komoditas dan perubahan 30 hari.
