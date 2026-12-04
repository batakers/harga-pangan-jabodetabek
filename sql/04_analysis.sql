-- 04_analysis.sql
-- Pertanyaan analisis. Contoh pertama sudah dijawab sebagai acuan;
-- sisanya ditulis sendiri (boleh dengan bantuan Claude Code).
--
-- Semua query membaca v_daily_price (dibuat di 02_transform.sql): tabel datar tanpa join, dan
-- data yang tercatat di dq_exclusions (salah input di sumber) sudah disaring di sana.

-- =====================================================================
-- Q1. Komoditas mana yang harganya paling tidak stabil?
--     Ukuran: coefficient of variation (CV) = simpangan baku / rata-rata.
--     CV dipakai, bukan simpangan baku saja, karena harga tiap komoditas beda skala
--     (cabai puluhan ribu, beras belasan ribu per kg).
-- =====================================================================
SELECT
    commodity,
    EXTRACT(YEAR FROM date)::int                    AS year,
    ROUND(AVG(price), 0)                            AS avg_price,
    ROUND(STDDEV_SAMP(price) / AVG(price) * 100, 1) AS cv_pct
FROM v_daily_price
WHERE market_type = 'traditional'
GROUP BY commodity, EXTRACT(YEAR FROM date)
ORDER BY year, cv_pct DESC;

-- Catatan (3 Des 2026): query ini menggabungkan 5 kota dalam satu CV, jadi selisih harga antarkota
-- ikut terhitung dan angkanya lebih tinggi (cabai 26-34 persen, beras 5-7). README, dashboard, dan
-- halaman web memakai CV per kota yang dirata-ratakan (v_volatility_yearly: cabai 22-31, beras 2-4),
-- karena itu yang dialami pembeli di satu kota. Satu definisi dipakai di semua tempat.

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
        commodity,
        DATE_TRUNC('month', date)::date AS month_start,
        AVG(price)                      AS avg_price
    FROM v_daily_price
    WHERE market_type = 'traditional'
      AND date < DATE '2026-12-01'
    GROUP BY commodity, DATE_TRUNC('month', date)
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
-- 4 tahun), sedangkan beras, gula, daging, dan minyak goreng kemasan hampir tidak musiman (selisih
-- puncak-lembah 2-5 poin; minyak goreng curah 8 poin). Catatan: Lebaran 2023-2025 jatuh di akhir Maret-April, jadi sebagian
-- puncak Maret-April bisa jadi efek Ramadan/Lebaran, bukan cuaca; dipisahkan di Q3.


-- =====================================================================
-- Q3. Apakah harga naik menjelang Ramadan/Lebaran dan akhir tahun (Natal–Tahun Baru)?
--     Petunjuk: bandingkan rata-rata 4 minggu sebelum tanggal tersebut dengan
--     4 minggu sebelumnya. Tanggal Lebaran berubah tiap tahun, jadi buat tabel kecil
--     berisi tanggal Idulfitri 2022–2026.
--
--     Metode: rata-rata harga 28 hari menjelang acara dibanding 28 hari sebelumnya, pasar
--     tradisional, 5 kota digabung. Untuk Lebaran, jendela "menjelang" kira-kira = bulan Ramadan.
--     Pembanding: perhitungan yang sama untuk setiap hari Senin (any_week). Tanpa pembanding ini,
--     kenaikan 3 persen tidak bisa dinilai besar atau biasa saja.
--     Tanggal = hari pertama libur Idulfitri di kalender libur nasional. 2022 terkonfirmasi dari
--     data (29 Apr dan 2-6 Mei kosong). Untuk 2026, sidang isbat bisa jatuh 21 Maret; sudah diuji,
--     selisih maksimum 4,4 poin untuk tahun itu saja (paling banyak 0,9 poin pada rata-rata 5 tahun).
-- =====================================================================
-- 1. Tanggal acara dari ref_event (hari pertama libur Idulfitri dan Natal, diisi di 02_transform.sql),
--    ditambah pembanding: setiap Senin. Senin pertama yang punya data 56 hari ke belakang = 28 Feb 2022.
WITH anchors AS (
    SELECT event, year, event_date FROM ref_event
    UNION ALL
    SELECT 'any_week', EXTRACT(YEAR FROM d)::int, d::date
    FROM generate_series(DATE '2022-02-28', DATE '2026-11-30', INTERVAL '7 days') AS d
),
-- 2. Harga harian per komoditas, rata-rata 5 kota, pasar tradisional.
--    (Salah input beras Bogor 4 Apr 2022, yang jatuh di jendela Lebaran 2022, sudah disaring view.)
daily AS (
    SELECT date, commodity, AVG(price) AS price
    FROM v_daily_price
    WHERE market_type = 'traditional'
    GROUP BY date, commodity
),
-- 3. Dua jendela 28 hari: "sebelum" (hari ke-56 s.d. ke-29 sebelum acara)
--    dan "menjelang" (hari ke-28 s.d. ke-1 sebelum acara).
windows AS (
    SELECT
        a.event, a.year, a.event_date, d.commodity,
        AVG(d.price) FILTER (WHERE d.date <  a.event_date - 28) AS avg_before,
        AVG(d.price) FILTER (WHERE d.date >= a.event_date - 28) AS avg_run_up
    FROM anchors a
    JOIN daily d ON d.date BETWEEN a.event_date - 56 AND a.event_date - 1
    GROUP BY a.event, a.year, a.event_date, d.commodity
),
changes AS (
    SELECT event, year, commodity, (avg_run_up / avg_before - 1) * 100 AS pct_change
    FROM windows
)
-- 4. Per komoditas: rata-rata kenaikan, di berapa tahun harga naik, dan perubahan 4 mingguan biasa
--    (any_4w_pct = rata-rata, any_4w_sd = simpangan baku; makin besar sd, makin "berisik").
SELECT
    commodity,
    ROUND(AVG(pct_change) FILTER (WHERE event = 'lebaran'), 1)                  AS lebaran_pct,
    COUNT(*) FILTER (WHERE event = 'lebaran' AND pct_change > 0)
        || '/' || COUNT(*) FILTER (WHERE event = 'lebaran')                     AS lebaran_years_up,
    ROUND(AVG(pct_change) FILTER (WHERE event = 'christmas'), 1)                AS christmas_pct,
    COUNT(*) FILTER (WHERE event = 'christmas' AND pct_change > 0)
        || '/' || COUNT(*) FILTER (WHERE event = 'christmas')                   AS christmas_years_up,
    ROUND(AVG(pct_change) FILTER (WHERE event = 'any_week'), 1)                 AS any_4w_pct,
    ROUND(STDDEV_SAMP(pct_change) FILTER (WHERE event = 'any_week'), 1)         AS any_4w_sd
FROM changes
GROUP BY commodity
ORDER BY lebaran_pct DESC;

-- Jawaban Q3 (dijalankan 3 Des 2026): ya untuk protein hewani menjelang Lebaran: daging sapi
-- (+3,2 persen), daging ayam (+4,0), dan telur (+2,1) naik di 5 dari 5 tahun, padahal perubahan
-- 4 mingguan biasanya sekitar 0 (untuk daging sapi kenaikan ini sekitar 2 kali simpangan bakunya);
-- bawang merah naik rata-rata 17 persen (5/5 tahun) tapi didominasi 2025 (+56). Menjelang Natal
-- yang konsisten naik adalah telur (+6,4, 4/4 tahun). Beras dan gula praktis tidak terpengaruh
-- kedua momen.
-- Catatan: (1) minyak goreng kemasan +5 persen menjelang Lebaran hanya karena 2022 (+23), yaitu
-- efek pencabutan HET 22 Mar 2022, bukan Lebaran. (2) Cabai terlalu berisik (sd 22-32 poin)
-- untuk disimpulkan; kenaikan cabai rawit +29 s.d. +38 menjelang Natal bertepatan dengan fase naik
-- musiman Okt -> Jan-Mar (Q2), jadi belum tentu karena Natal.


-- =====================================================================
-- Q4. Seberapa besar selisih harga pasar tradisional vs pasar modern?
--     Apakah selisihnya berubah saat harga sedang naik?
--
--     Metode: self-join harga tradisional dan modern di tanggal, komoditas, dan kota yang sama;
--     selisih = modern / tradisional - 1. Dipakai median, bukan rata-rata, karena ada lonjakan dan
--     harga modern yang diam berminggu-minggu. "Harga sedang naik" = 20 persen hari dengan
--     kenaikan harga tradisional 28 hari tercepat, dihitung per komoditas (PERCENT_RANK). Ambang
--     tetap seperti "naik 10 persen" tidak adil: untuk beras itu langka, untuk cabai biasa.
--     Minyak Goreng Curah tidak ikut karena tidak dijual di pasar modern.
--
--     Catatan performa: versi awal memakai self-join (tradisional JOIN modern JOIN tradisional 28 hari
--     lalu). Planner menebak hasil join hanya puluhan baris (padahal 120 ribu), memilih nested loop,
--     dan query butuh >20 detik. Versi ini tidak memakai join sama sekali: pivot dengan agregasi
--     bersyarat (satu baris per tanggal x komoditas x kota), lalu window frame untuk harga 28 hari lalu.
-- =====================================================================
-- 1. Pivot: harga tradisional dan modern berdampingan dalam satu baris.
WITH paired AS (
    SELECT
        date, commodity, city,
        MAX(price) FILTER (WHERE market_type = 'traditional') AS traditional_price,
        MAX(price) FILTER (WHERE market_type = 'modern')      AS modern_price
    FROM v_daily_price
    GROUP BY date, commodity, city
),
-- 2. Harga tradisional TEPAT 28 hari sebelumnya (hari yang sama dalam minggu). Frame RANGE 28..28 hari
--    hanya berisi tanggal itu; NULL kalau tanggal itu tidak ada datanya.
with_prev AS (
    SELECT
        *,
        LAST_VALUE(traditional_price) OVER (
            PARTITION BY commodity, city ORDER BY date
            RANGE BETWEEN INTERVAL '28 days' PRECEDING AND INTERVAL '28 days' PRECEDING
        ) AS traditional_28d_ago
    FROM paired
),
-- 3. Hanya hari yang punya kedua harga. gap_pct > 0 = pasar modern lebih mahal.
--    traditional_change_28d NULL = tidak ada data 28 hari lalu (tetap dihitung di median_gap_pct).
pairs AS (
    SELECT
        date, commodity, city, traditional_price, modern_price,
        (modern_price / traditional_price - 1) * 100            AS gap_pct,
        (traditional_price / traditional_28d_ago - 1) * 100     AS traditional_change_28d
    FROM with_prev
    WHERE traditional_price IS NOT NULL
      AND modern_price IS NOT NULL
),
-- 4. Bagi hari menjadi 5 kelompok per komoditas menurut perubahan itu.
--    1 = turun paling cepat, 5 = naik paling cepat ("harga sedang naik").
--    Peringkat tengah, bukan NTILE: NTILE membagi nilai kembar (mis. ratusan hari daging sapi dengan
--    perubahan tepat 0) ke kelompok berbeda secara acak, jadi hasilnya bisa berubah walau datanya sama.
--    Peringkat tengah = (PERCENT_RANK + CUME_DIST) / 2: nilai kembar mendapat posisi di tengah
--    blok mereka, jadi hari "tidak berubah" masuk kelompok normal, bukan "turun" atau "naik".
--    Akibatnya ukuran kelompok bisa tidak tepat 20 persen untuk komoditas yang harganya jarang berubah.
--    Baris tanpa perubahan (NULL) dipisah di PARTITION BY supaya tidak ikut diperingkat.
ranked_change AS (
    SELECT
        *,
        (PERCENT_RANK() OVER w + CUME_DIST() OVER w) / 2 AS mid_rank
    FROM pairs
    WINDOW w AS (PARTITION BY commodity, traditional_change_28d IS NULL ORDER BY traditional_change_28d)
),
phased AS (
    SELECT
        *,
        CASE WHEN traditional_change_28d IS NOT NULL THEN
            LEAST(5, FLOOR(mid_rank * 5) + 1)
        END AS change_quintile
    FROM ranked_change
)
-- 5. Per komoditas: selisih median keseluruhan, porsi hari modern lebih mahal,
--    dan selisih median saat harga turun / normal / naik.
SELECT
    commodity,
    COUNT(*)                                                                        AS n_pairs,
    ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY gap_pct)::numeric, 1)         AS median_gap_pct,
    ROUND(AVG((gap_pct > 0)::int) * 100, 0)                                         AS share_modern_higher,
    ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY gap_pct)
           FILTER (WHERE change_quintile = 1))::numeric, 1)                         AS gap_when_falling,
    ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY gap_pct)
           FILTER (WHERE change_quintile BETWEEN 2 AND 4))::numeric, 1)             AS gap_normal,
    ROUND((PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY gap_pct)
           FILTER (WHERE change_quintile = 5))::numeric, 1)                         AS gap_when_rising,
    ROUND(AVG(traditional_change_28d) FILTER (WHERE change_quintile = 5)::numeric, 1) AS rising_avg_change
FROM phased
GROUP BY commodity
ORDER BY median_gap_pct DESC;

-- Jawaban Q4 (dijalankan 3 Des 2026): pasar modern jauh lebih mahal untuk cabai (median +65 s.d.
-- +74 persen), bawang merah (+50), bawang putih (+29), dan daging (+16 s.d. +26), tapi justru lebih
-- murah untuk beras (-1 s.d. -10) dan gula (-6 s.d. -10); telur hampir sama (-0,7). Ya, selisihnya
-- berubah: saat harga tradisional naik cepat, selisih cabai dan bawang merah menyusut sekitar separuh
-- (cabai merah keriting +73 normal -> +39), dan saat harga turun melebar (+106). Penyebabnya harga
-- modern bereaksi lebih lambat dan lebih kecil: dalam 28 hari ketika harga tradisional cabai keriting
-- naik rata-rata 47 persen, harga modern hanya naik 14, lalu menyusul 15 lagi di 28 hari berikutnya
-- (dicek terpisah dengan pandas). Untuk daging sapi selisihnya tetap (sekitar +26 di semua kondisi);
-- untuk beras dan gula hanya bergeser 1-4 poin (pasar modern sedikit lebih murah lagi saat harga naik).
-- Catatan: harga modern bisa mewakili kemasan/kualitas berbeda; data pasar modern Bekasi paling
-- banyak kosong (docs/KUALITAS-DATA.md).


-- =====================================================================
-- Q5. Kota mana di Jabodetabek yang paling mahal dan paling murah untuk tiap komoditas?
--
--     Metode: bandingkan kota di HARI YANG SAMA. Harga relatif = harga kota / rata-rata 5 kota
--     hari itu (1,08 = 8 persen di atas rata-rata Jabodetabek), hanya hari ketika kelima kota
--     punya harga (99,2 persen baris). Pasar tradisional saja.
--     Kenapa bukan median harga mentah per kota? Harga naik terus selama 2022-2026, jadi median
--     seluruh periode lebih banyak mencerminkan tren daripada beda antarkota. Contoh beras medium I:
--     median mentah Bogor 15.650 > Jakarta Pusat 15.600, padahal Jakarta Pusat lebih mahal di
--     83 persen hari. Dua metode ini memberi jawaban berbeda untuk 9 dari 21 komoditas.
-- =====================================================================
-- 1. Harga harian per kota, pasar tradisional.
WITH daily AS (
    SELECT date, commodity, city, price
    FROM v_daily_price
    WHERE market_type = 'traditional'
),
-- 2. Harga relatif = harga kota / rata-rata 5 kota di hari yang sama.
relative AS (
    SELECT
        date, commodity, city,
        price / AVG(price) OVER (PARTITION BY commodity, date) AS rel_price,
        COUNT(*) OVER (PARTITION BY commodity, date)            AS n_cities
    FROM daily
),
-- 3. Hanya hari di mana kelima kota punya harga (filter window function harus di CTE terpisah).
complete AS (
    SELECT date, commodity, city, rel_price
    FROM relative
    WHERE n_cities = 5
),
-- 4. Konsistensi: median harga relatif per kota per tahun, lalu peringkat per tahun.
yearly AS (
    SELECT
        commodity, city,
        RANK() OVER (PARTITION BY commodity, year ORDER BY median_rel DESC) AS rank_high,
        RANK() OVER (PARTITION BY commodity, year ORDER BY median_rel ASC)  AS rank_low
    FROM (
        SELECT commodity, city, EXTRACT(YEAR FROM date)::int AS year,
               PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY rel_price) AS median_rel
        FROM complete
        GROUP BY commodity, city, EXTRACT(YEAR FROM date)
    ) AS city_year
),
consistency AS (
    SELECT
        commodity, city,
        COUNT(*) FILTER (WHERE rank_high = 1) AS years_top,
        COUNT(*) FILTER (WHERE rank_low = 1)  AS years_bottom,
        COUNT(*)                              AS n_years
    FROM yearly
    GROUP BY commodity, city
),
-- 5. Median harga relatif per kota untuk seluruh periode, lalu urutkan per komoditas.
ranked AS (
    SELECT
        t.commodity, t.city, t.median_rel,
        k.years_top, k.years_bottom, k.n_years,
        ROW_NUMBER() OVER (PARTITION BY t.commodity ORDER BY t.median_rel DESC) AS pos_high,
        ROW_NUMBER() OVER (PARTITION BY t.commodity ORDER BY t.median_rel ASC)  AS pos_low
    FROM (
        SELECT commodity, city,
               PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY rel_price) AS median_rel
        FROM complete
        GROUP BY commodity, city
    ) AS t
    JOIN consistency k USING (commodity, city)
)
SELECT
    h.commodity,
    h.city                                          AS most_expensive_city,
    ROUND(((h.median_rel - 1) * 100)::numeric, 1)   AS premium_pct,
    h.years_top || '/' || h.n_years                 AS years_most_expensive,
    l.city                                          AS cheapest_city,
    ROUND(((l.median_rel - 1) * 100)::numeric, 1)   AS discount_pct,
    l.years_bottom || '/' || l.n_years              AS years_cheapest,
    ROUND(((h.median_rel - l.median_rel) * 100)::numeric, 1) AS spread_points
FROM ranked h
JOIN ranked l ON l.commodity = h.commodity AND l.pos_low = 1
WHERE h.pos_high = 1
ORDER BY spread_points DESC;

-- Jawaban Q5 (dijalankan 3 Des 2026): Kota Jakarta Pusat termahal untuk 13 dari 21 komoditas,
-- terutama beras dan bawang putih, dan biasanya konsisten 4-5 dari 5 tahun (bawang putih +14 persen
-- di atas rata-rata 5 kota). Kota Bogor termurah untuk cabai dan bawang merah, 5 dari 5 tahun untuk
-- cabai merah besar, cabai rawit hijau, dan bawang merah. Selisih terbesar ada di cabai merah besar:
-- Jakarta Pusat +10 dan Bogor -20 dari rata-rata (30 poin). Telur, gula premium, daging sapi
-- kualitas 2, dan minyak kemasan 2 hampir sama di semua kota (selisih di bawah 4 poin).
-- Catatan: Jakarta Pusat mewakili seluruh DKI (kota DKI lain tidak ada di PIHPS). Dugaan, belum
-- dicek: Bogor lebih dekat ke sentra sayur dan cabai di dataran tinggi Jawa Barat.


-- =====================================================================
-- Q6. Kenaikan harga terbesar dalam 30 hari: kapan terjadi dan berapa persen?
--     Petunjuk: window function LAG atau self-join dengan selisih tanggal.
--
--     Metode: harga Jabodetabek per hari (rata-rata 5 kota, pasar tradisional) dibanding harga
--     sekitar 30 hari sebelumnya; diambil kenaikan terbesar per komoditas. Rata-rata 5 kota dipakai
--     supaya hasil teratas bukan salah input satu kota (beras Bogor "naik" 229 persen sehari).
--     Kenapa bukan LAG atau self-join ke date - 30?
--     - LAG(price, 20) = 20 BARIS sebelumnya; karena libur dan data kosong, itu tidak selalu 30 hari.
--     - date - 30 dari hari Senin/Selasa jatuh di akhir pekan, jadi 40 persen hari tidak punya pasangan.
--     Solusi: window frame RANGE BETWEEN INTERVAL '37 days' PRECEDING AND INTERVAL '30 days' PRECEDING,
--     lalu LAST_VALUE = harga pada tanggal terakhir yang berjarak 30-37 hari ke belakang.
--     Hasil dicocokkan dengan pandas merge_asof: sama untuk 21 dari 21 komoditas.
-- =====================================================================
-- 1. Harga Jabodetabek per hari = rata-rata 5 kota, pasar tradisional, hanya hari ketika kelima
--    kota punya harga. (Salah input beras Bogor 4 Apr 2022 disaring view, jadi hari itu tidak lengkap.)
WITH daily AS (
    SELECT date, commodity, AVG(price) AS price
    FROM v_daily_price
    WHERE market_type = 'traditional'
    GROUP BY date, commodity
    HAVING COUNT(*) = 5
),
-- 2. Harga awal = harga pada tanggal terakhir yang berjarak 30-37 hari ke belakang.
--    RANGE + INTERVAL memilih baris menurut jarak tanggal, bukan jumlah baris seperti LAG.
changes AS (
    SELECT
        commodity,
        LAST_VALUE(date)  OVER w AS start_date,
        date                     AS end_date,
        LAST_VALUE(price) OVER w AS start_price,
        price                    AS end_price
    FROM daily
    WINDOW w AS (
        PARTITION BY commodity ORDER BY date
        RANGE BETWEEN INTERVAL '37 days' PRECEDING AND INTERVAL '30 days' PRECEDING
    )
),
-- 3. Kenaikan terbesar per komoditas.
ranked AS (
    SELECT
        *,
        (end_price / start_price - 1) * 100 AS pct_change,
        ROW_NUMBER() OVER (PARTITION BY commodity ORDER BY end_price / start_price DESC) AS pos
    FROM changes
    WHERE start_price IS NOT NULL
)
SELECT
    commodity,
    start_date,
    end_date,
    ROUND(start_price, 0)  AS start_price,
    ROUND(end_price, 0)    AS end_price,
    ROUND(pct_change, 1)   AS pct_change
FROM ranked
WHERE pos = 1
ORDER BY pct_change DESC;

-- Jawaban Q6 (dijalankan 3 Des 2026): kenaikan terbesar terjadi pada cabai di akhir 2024. Cabai rawit
-- merah naik 176 persen dalam 30 hari (43.550 -> 120.380 per kg, 9 Des 2024 - 8 Jan 2025); cabai merah
-- keriting +143, cabai rawit hijau +109, dan cabai merah besar +84 juga di periode Nov 2024 - Jan 2025.
-- Berikutnya bawang merah +94 (22 Mar - 23 Apr 2024, sekitar Lebaran 2024), minyak goreng kemasan +39
-- (Mar-Apr 2022, pencabutan HET), dan daging sapi +15 (Apr 2022, menjelang Lebaran 2022). Beras paling
-- stabil: kenaikan 30 hari terbesar hanya 6-8,5 persen, di Agu-Sep 2023 dan Jan-Feb 2024, bagian dari
-- kenaikan harga beras 2023-2024 yang juga terlihat di Q2.


-- =====================================================================
-- Temuan utama (dari Q1-Q6, data Jan 2022 - Nov 2026)
--
-- 1. Cabai adalah risiko biaya terbesar. Dalam setahun, harga cabai di satu kota bergeser rata-rata
--    22-31 persen dari rata-ratanya, bawang merah 21 persen, sedangkan beras hanya 2-4 persen dan
--    daging sapi 2-3 persen. Angka ini koefisien variasi per kota yang dirata-ratakan
--    (v_volatility_yearly), definisi yang sama dengan README, dashboard, dan halaman web. Query Q1
--    di atas menggabungkan 5 kota sehingga angkanya lebih tinggi (lihat catatan di Q1).
--    Dalam 30 hari harga cabai bisa naik lebih dari dua kali lipat: cabai rawit merah +176 persen
--    dari 9 Des 2024 ke 8 Jan 2025 (Q6).
--    Artinya: jangan menetapkan harga jual menu berdasarkan harga cabai saat sedang murah. Siapkan
--    cadangan anggaran atau menu pengganti untuk masakan yang banyak memakai cabai.
--
-- 2. Cabai dan bawang merah punya musim, bahan lain hampir tidak. Keduanya biasanya mahal di
--    Januari-April (musim hujan) dan murah di September-Oktober: cabai rawit merah di bulan Maret
--    sekitar 39 persen di atas tren, di bulan September 23 persen di bawahnya. Pola bawang merah
--    (puncak April, terendah September) muncul di 4 dari 4 tahun. Lonjakan cabai terbesar terjadi
--    saat harga mulai naik di akhir tahun. Beras, gula, daging, dan minyak goreng kemasan hanya
--    bergeser 2-5 poin sepanjang tahun, minyak goreng curah 8 poin (Q2, Q6).
--    Artinya: periode paling berisiko untuk biaya bumbu adalah November sampai April.
--
-- 3. Lebaran menaikkan harga protein hewani, sedikit tapi konsisten. Dalam 4 minggu menjelang
--    Lebaran (kira-kira bulan Ramadan), daging sapi naik 3,2 persen, daging ayam 4,0, dan telur 2,1
--    dibanding sebulan sebelumnya, terjadi di 5 dari 5 tahun. Perubahan 4 mingguan di luar momen
--    itu biasanya sekitar 0. Menjelang Natal, telur naik 6,4 persen (4 dari 4 tahun). Beras dan gula
--    praktis tidak terpengaruh (Q3).
--    Artinya: belanja atau sepakati harga daging dan telur sebelum Ramadan. Beras tidak perlu ditimbun.
--
-- 4. Tempat belanja menentukan biaya. Pasar modern 50-74 persen lebih mahal untuk cabai dan bawang
--    merah, dan 16-29 persen untuk daging dan bawang putih, tapi 1-10 persen lebih murah untuk beras
--    dan gula. Harga di pasar modern bereaksi lambat: saat harga cabai keriting di pasar tradisional
--    naik 47 persen dalam sebulan, di pasar modern hanya naik 14 lalu menyusul sebulan kemudian.
--    Selisihnya menyempit saat harga melonjak (cabai keriting dari +73 menjadi +39 persen), tapi pasar
--    tradisional tetap lebih murah (Q4).
--    Artinya: beli cabai, bawang, dan daging di pasar tradisional; beras dan gula di supermarket.
--
-- 5. Lokasi juga berpengaruh. Kota Jakarta Pusat paling mahal untuk 13 dari 21 komoditas, terutama
--    beras, bawang putih, dan cabai. Kota Bogor paling murah untuk cabai dan bawang merah, konsisten
--    5 dari 5 tahun untuk cabai merah besar, cabai rawit hijau, dan bawang merah. Selisih terbesar
--    ada di cabai merah besar: Bogor sekitar 20 persen di bawah rata-rata 5 kota, Jakarta Pusat
--    10 persen di atasnya (Q5).
--    Artinya: usaha di Jakarta bisa berhemat dengan memasok cabai dari Bogor, asalkan ongkos
--    angkutnya tidak menghabiskan selisih harga itu.
--
-- Keterbatasan: hanya 5 kota (DKI diwakili Kota Jakarta Pusat). Harga adalah rata-rata pasar sampel
-- PIHPS, bukan harga beli grosir. Analisis memakai pasar tradisional, kecuali Q4. Detail kualitas
-- data ada di docs/KUALITAS-DATA.md.
-- =====================================================================
