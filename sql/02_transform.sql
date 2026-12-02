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

-- ---------------------------------------------------------------------
-- Tabel referensi (keputusan manusia). Tambah baris baru di sini, lalu jalankan ulang load_db.
-- ---------------------------------------------------------------------

-- Data yang dikeluarkan. Alasan lengkap ada di docs/KUALITAS-DATA.md.
INSERT INTO dq_exclusions (date, commodity, city, market_type, reason) VALUES
    (DATE '2022-04-04', 'Beras Kualitas Super II', 'Kota Bogor', 'traditional',
     'Salah input di sumber: 13.750 -> 45.250 -> 13.750 keesokan harinya (KUALITAS-DATA.md temuan 1)')
ON CONFLICT (date, commodity, city, market_type) DO UPDATE SET reason = EXCLUDED.reason;

-- Hari pertama libur Idulfitri (kalender libur nasional) dan Natal.
-- 2022 terkonfirmasi dari data; Lebaran 2026 bisa 21 Maret menurut sidang isbat (dampak kecil, lihat Q3).
INSERT INTO ref_event (event, year, event_date) VALUES
    ('lebaran',   2022, DATE '2022-05-02'),
    ('lebaran',   2023, DATE '2023-04-22'),
    ('lebaran',   2024, DATE '2024-04-10'),
    ('lebaran',   2025, DATE '2025-03-31'),
    ('lebaran',   2026, DATE '2026-03-20'),
    ('christmas', 2022, DATE '2022-12-25'),
    ('christmas', 2023, DATE '2023-12-25'),
    ('christmas', 2024, DATE '2024-12-25'),
    ('christmas', 2025, DATE '2025-12-25')
ON CONFLICT (event, year) DO UPDATE SET event_date = EXCLUDED.event_date;

-- ---------------------------------------------------------------------
-- View dasar untuk analisis (04) dan dashboard (05): tabel datar tanpa join,
-- data di dq_exclusions sudah disaring. Ada di file ini (bukan 05) karena 04 memakainya.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_daily_price AS
SELECT
    f.date,
    c.name                                      AS commodity,
    CASE
        WHEN starts_with(c.name, 'Beras')        THEN 'Beras'
        WHEN starts_with(c.name, 'Daging Ayam')  THEN 'Daging Ayam'
        WHEN starts_with(c.name, 'Daging Sapi')  THEN 'Daging Sapi'
        WHEN starts_with(c.name, 'Telur Ayam')   THEN 'Telur Ayam'
        WHEN starts_with(c.name, 'Bawang Merah') THEN 'Bawang Merah'
        WHEN starts_with(c.name, 'Bawang Putih') THEN 'Bawang Putih'
        WHEN starts_with(c.name, 'Cabai Merah')  THEN 'Cabai Merah'
        WHEN starts_with(c.name, 'Cabai Rawit')  THEN 'Cabai Rawit'
        WHEN starts_with(c.name, 'Minyak Goreng') THEN 'Minyak Goreng'
        WHEN starts_with(c.name, 'Gula Pasir')   THEN 'Gula Pasir'
        ELSE 'Lainnya'
    END                                         AS commodity_group,
    c.unit,
    r.province,
    r.city,
    m.name                                      AS market_type,
    f.price,
    -- Penanda 28 hari menjelang acara (jendela yang sama dengan Q3), NULL kalau hari biasa.
    (SELECT CASE e.event WHEN 'lebaran' THEN 'Menjelang Lebaran' ELSE 'Menjelang Natal' END
     FROM ref_event e
     WHERE f.date BETWEEN e.event_date - 28 AND e.event_date - 1
     LIMIT 1)                                   AS event_window,
    -- Label untuk dashboard (penontonnya berbahasa Indonesia). Ditaruh di akhir karena
    -- CREATE OR REPLACE VIEW hanya boleh menambah kolom di belakang.
    CASE m.name
        WHEN 'traditional' THEN 'Pasar tradisional'
        WHEN 'modern'      THEN 'Pasar modern'
        WHEN 'wholesale'   THEN 'Pedagang besar'
        WHEN 'producer'    THEN 'Produsen'
        ELSE m.name
    END                                         AS market_label
FROM fact_daily_price f
JOIN dim_commodity   c USING (commodity_id)
JOIN dim_region      r USING (region_id)
JOIN dim_market_type m USING (market_type_id)
WHERE NOT EXISTS (
    SELECT 1
    FROM dq_exclusions x
    WHERE x.date = f.date
      AND x.commodity = c.name
      AND x.city = r.city
      AND x.market_type = m.name
);

-- Perbarui statistik tabel untuk query planner. Tabel kecil (dimensi, referensi) tidak pernah
-- dianalisis otomatis oleh autovacuum (ambangnya 50 baris berubah). Tanpa statistik, planner menebak
-- 850 baris per tabel dan bisa memilih nested loop yang sangat lambat (Q4 dari 1 detik jadi >20 detik).
ANALYZE dim_commodity, dim_region, dim_market_type, dq_exclusions, ref_event,
        stg_food_prices, fact_daily_price;
