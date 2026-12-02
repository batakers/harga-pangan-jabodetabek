-- 01_schema.sql
-- Membuat tabel staging dan star schema. Aman dijalankan berulang kali.
--
-- Alur: data/processed/food_prices.csv -> stg_food_prices -> (02_transform.sql) -> dim_* + fact_daily_price

-- Staging: salinan apa adanya dari CSV rapi. Dikosongkan setiap kali load ulang.
CREATE TABLE IF NOT EXISTS stg_food_prices (
    date         DATE           NOT NULL,
    commodity    TEXT           NOT NULL,
    province     TEXT           NOT NULL,
    city         TEXT,                      -- NULL = data tingkat provinsi
    market_type  TEXT           NOT NULL,   -- traditional | modern | wholesale | producer
    market_name  TEXT,                      -- NULL kalau data sudah rata-rata kota/provinsi
    price        NUMERIC(12, 2),            -- Rupiah per unit; NULL = tidak ada data
    unit         TEXT,                      -- kg | liter | ...
    source       TEXT           NOT NULL DEFAULT 'PIHPS',
    loaded_at    TIMESTAMPTZ    NOT NULL DEFAULT now()
);

-- Dimensi
CREATE TABLE IF NOT EXISTS dim_commodity (
    commodity_id  SERIAL PRIMARY KEY,
    name          TEXT NOT NULL UNIQUE,
    unit          TEXT
);

CREATE TABLE IF NOT EXISTS dim_region (
    region_id  SERIAL PRIMARY KEY,
    province   TEXT NOT NULL,
    city       TEXT NOT NULL,               -- '(province-level)' untuk data tingkat provinsi
    UNIQUE (province, city)
);

CREATE TABLE IF NOT EXISTS dim_market_type (
    market_type_id  SERIAL PRIMARY KEY,
    name            TEXT NOT NULL UNIQUE
);

-- Fakta: satu harga rata-rata per tanggal x komoditas x wilayah x jenis pasar
CREATE TABLE IF NOT EXISTS fact_daily_price (
    date            DATE          NOT NULL,
    commodity_id    INT           NOT NULL REFERENCES dim_commodity (commodity_id),
    region_id       INT           NOT NULL REFERENCES dim_region (region_id),
    market_type_id  INT           NOT NULL REFERENCES dim_market_type (market_type_id),
    price           NUMERIC(12, 2) NOT NULL CHECK (price > 0),
    PRIMARY KEY (date, commodity_id, region_id, market_type_id)
);

CREATE INDEX IF NOT EXISTS idx_fact_commodity_date ON fact_daily_price (commodity_id, date);

-- Tabel referensi. Isinya keputusan manusia, bukan data dari PIHPS, jadi diisi di 02_transform.sql.
-- Kuncinya memakai nama (bukan id) supaya mudah dibaca dan ditambah dengan tangan.

-- Data yang dikeluarkan dari analisis dan dashboard (mis. salah input di sumber).
-- Barisnya TIDAK dihapus dari fact_daily_price; v_daily_price yang menyaringnya.
CREATE TABLE IF NOT EXISTS dq_exclusions (
    date         DATE  NOT NULL,
    commodity    TEXT  NOT NULL,
    city         TEXT  NOT NULL,
    market_type  TEXT  NOT NULL,
    reason       TEXT  NOT NULL,
    PRIMARY KEY (date, commodity, city, market_type)
);

-- Tanggal acara untuk analisis Lebaran/Natal (Q3) dan penanda di dashboard.
CREATE TABLE IF NOT EXISTS ref_event (
    event       TEXT  NOT NULL,   -- lebaran | christmas
    year        INT   NOT NULL,
    event_date  DATE  NOT NULL,   -- hari pertama libur
    PRIMARY KEY (event, year)
);
