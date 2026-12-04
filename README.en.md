# Jabodetabek Food Prices: Dashboard & Forecasting

Analysis of daily prices for 21 staple foods across 5 cities in Greater Jakarta (Jabodetabek), Jan 2022 – Dec 2026, for restaurants and caterers. The project answers four questions: which staples carry the most price risk, when prices usually rise, where buying is cheaper, and how far ahead prices can be forecast.

**Interactive page:** https://batakers.github.io/harga-pangan-jabodetabek/ · **Dashboard:** https://datastudio.google.com/reporting/4c19decc-894d-482c-9d4b-63d30e3733ec · *Versi Bahasa Indonesia: [README.md](README.md)*

Tools: Python (pandas, statsmodels, Plotly), PostgreSQL (Neon), SQL, Data Studio (Looker Studio).

> The interactive page, the dashboard and the code comments are in Indonesian. Column, table and function names are in English.

## Problem

Food businesses are exposed to swings in the price of staples such as chili, shallots, rice and eggs. This project answers three questions:

1. Which commodities have the least stable prices?
2. When do prices usually rise (seasonality, Ramadan/Eid al-Fitr, year-end)?
3. What will prices be 2–4 weeks ahead, and how accurate is that compared with the simplest possible method (a baseline)?

## Data

- **Source:** Bank Indonesia's National Strategic Food Price Information Centre (PIHPS) — https://www.bi.go.id/hargapangan
- **Coverage:**
  - Daily prices (working days), 3 Jan 2022 – 1 Dec 2026.
  - 21 items from 10 commodity groups, in traditional and modern markets.
  - Central Jakarta, Bogor, Depok, Bekasi and Tangerang. These are the only 5 Jabodetabek cities PIHPS publishes.
- **Size:** 50 files (2 market types × 5 cities × 5 years), 262,810 rows, 255,055 non-empty prices. One data-entry error is excluded, so the analysis, dashboard and web page use 255,054 prices.
- How the data was collected: [`docs/SUMBER-DATA.md`](docs/SUMBER-DATA.md). Data-quality checks: [`docs/KUALITAS-DATA.md`](docs/KUALITAS-DATA.md).

## Approach

```
PIHPS  ->  src/download.py  ->  data/raw/*.json  ->  src/ingest.py  ->  data/processed/food_prices.csv
                                                                                 |
                                                                           src/load_db.py
                                                                                 v
            PostgreSQL (Neon): staging -> star schema -> v_daily_price (bad entries filtered out)
                                                 |
                     +---------------------------+----------------------------+
                     v                           v                            v
          sql/04_analysis.sql         sql/05_dashboard_views.sql      src/forecast.py
          (6 analysis questions)      -> Data Studio (3 pages)        (1-4 week forecasts)
```

Key decisions:

- **Reproducible collection.** The data comes from the JSON endpoint behind the PIHPS page, one request per city × market type × year, with a 10-second pause between requests. It was cross-checked against the site's Excel export: all 5,460 rows were identical.
- **Star schema in PostgreSQL** (`fact_daily_price` plus commodity, region and market-type dimensions). One clean view, `v_daily_price`, feeds both the analysis and the dashboard. Data-entry errors are logged in a `dq_exclusions` table with a reason, not deleted.
- **Analysis that avoids common traps.** Method decisions in [`sql/04_analysis.sql`](sql/04_analysis.sql):
  - Seasonality is measured against a 12-month moving average, not the yearly mean. The yearly-mean method is fooled by the upward trend in rice prices.
  - Cities are compared **on the same day**. Comparing raw medians gives a different answer for 9 of the 21 commodities.
  - The pre-Eid price rise is compared with a typical 4-week change, not with zero.
- **Forecasting with honest evaluation.** The weekly series are evaluated two ways: an 8-week holdout, and a rolling-origin backtest (52 origins × 1–4 week horizons). The ARIMA order was chosen only from data before the backtest period, so no information leaks from the test data. Prediction intervals come from the real backtest errors (10th–90th percentiles), not from an assumed normal distribution.
- **Three layers of visualization for three needs.**
  - **The Data Studio dashboard** is for exploration with filters.
  - **A Plotly web page** ([`src/build_site.py`](src/build_site.py)) tells the findings interactively. It is a static file on GitHub Pages: free, no server, and no database credentials anywhere public.
  - **Static charts** in this README have titles that state the conclusion, not just the chart's name.
  - All three share the same colors and number formats ([`src/style.py`](src/style.py)).

## Findings

1. **Chili is the largest cost risk.**
   - Over a year, chili prices in a single city vary by 22–31% of their mean (coefficient of variation, computed per city and then averaged, as on the dashboard and the interactive page). Shallots vary by 21%, rice by only 2–4%, and beef by 2–3%.
   - Bird's-eye chili once rose **176%** in 30 days (9 Dec 2024 → 8 Jan 2025).
2. **Chili and shallots are seasonal; other staples barely are.**
   - Both are usually expensive in January–April and cheap in September–October. Bird's-eye chili, for example, runs about 39% above trend in March and 23% below it in September.
   - The shallot pattern (peak in April, trough in September) appears in 4 of 4 years.
   - Rice, sugar, meat and packaged cooking oil move only 2–5 points over the year.
3. **Eid al-Fitr raises animal-protein prices: a small but consistent effect.**
   - In the 4 weeks before Eid, beef rose 3.2%, chicken 4.0% and eggs 2.1%. All three rose in 5 of 5 years, while a typical 4-week change is about 0%.
   - Before Christmas, eggs rose 6.4% (4 of 4 years).
   - Rice and sugar are practically unaffected.
4. **Where you buy matters.**
   - Compared with traditional markets, modern markets are 50–74% more expensive for chili and shallots, and 16–29% for meat and garlic. They are 1–10% cheaper for rice and sugar.
   - Modern-market prices react slowly. When traditional-market chili prices rose 47% in a month, modern-market prices rose only 14%, then caught up the following month.
5. **Location matters too.**
   - Central Jakarta is the most expensive city for 13 of 21 commodities.
   - Bogor is the cheapest for chili and shallots, consistently in 5 of 5 years. For large red chili, Bogor is about 20% below the five-city average.
6. **The best forecast for 2–4 weeks ahead is this week's price.** Details follow.

### Price forecasting

Two weekly series were tested, both traditional markets in Central Jakarta:
- **Curly red chili:** the most volatile.
- **Medium rice (grade I):** stable, with an upward trend.

Four models were compared:
- **Naive:** next week's price equals this week's.
- **Seasonal naive:** equals the price 52 weeks earlier.
- **ETS:** exponential smoothing with a damped trend.
- **ARIMA + Fourier terms:** a SARIMA-type model for a 52-week season.

Code: [`src/forecast.py`](src/forecast.py).

| MAPE (%) | Chili: backtest, 52 origins, 1–4 wks | Chili: 8-week holdout | Rice: backtest | Rice: 8-week holdout |
|---|---|---|---|---|
| **Naive** | **13.0** | 14.2 | **0.13** | **0.00** |
| ETS | 13.0 | 14.2 | 0.19 | 0.17 |
| ARIMA + Fourier | 14.4 | 11.8 | 0.32 | 0.30 |
| Seasonal naive | 24.5 | **7.6** | 4.37 | 2.64 |

**The more complex models did not beat the naive baseline.** That is the result, reported as is:

- **Chili.**
  - ETS "learned" that the best guess is the last price (α = 1, trend ≈ 0), so it matches naive exactly.
  - The seasonal pattern (ARIMA + Fourier) made errors larger, about 11% more than naive.
  - Naive's average error grows with the horizon: about Rp3,900/kg (7%) one week ahead, Rp6,500/kg (12%) two weeks ahead and Rp9,200/kg (17%) four weeks ahead.
- **A single 8-week holdout is misleading on its own.** Seasonal naive wins it easily (7.6%). In the one-year backtest, however, it is the worst model, beating naive at only 16 of 52 origins. One 8-week window is just one sample of the future.
- **Rice.** Its price changes rarely and in small steps, so this week's price misses by less than 0.2%.
- **What this means for a caterer:** use this week's price as the midpoint.
  - For chili, the average error is 12–17%, but it is occasionally much larger.
  - For the budget to be enough in 9 cases out of 10, keep a buffer of about **+23% two weeks ahead** and **+34% four weeks ahead**, especially around year-end and early in the year (finding 2).
  - These are the upper ends of the 80% range in the first chart. That range comes from 52 real backtest errors, so treat it as a rough estimate.

![Curly red chili, next 4 weeks: forecast with its error range](reports/figures/forecast_next4w_cabai_merah_keriting.png)

![One test window can mislead: 8-week holdout vs 52-week backtest](reports/figures/evaluation_cabai_merah_keriting.png)

The same charts for rice, the 4-week forecast with its range, and every metric are in [`reports/`](reports/). Chart text is in Indonesian:
- "minggu" = week
- "uji" = test
- "Prediksi" = forecast
- "Rentang" = range
- "kesalahan" = error
- "Satu jendela uji bisa menipu" = one test window can mislead

## Interactive page and dashboard

**Interactive page:** https://batakers.github.io/harga-pangan-jabodetabek/

Every finding above on one page. The charts show values on hover, and there are a few controls:
- a commodity dropdown for weekly trends, with a range slider
- Eid/Christmas toggles
- a series dropdown for the forecasts

The page is built by `python -m src.build_site` from the same database. Its data is a snapshot, so rebuild it after the data is refreshed.

**Data Studio dashboard:** https://datastudio.google.com/reporting/4c19decc-894d-482c-9d4b-63d30e3733ec

![Summary page of the Data Studio dashboard](reports/figures/dashboard_ringkasan.jpg)

- **Ringkasan (Summary):** latest-price cards for bird's eye chili, curly red chili, shallots and medium rice I, a table of the 30-day change per commodity, and the 10 least stable commodities. Filters: market type, city, commodity group.
- **Tren & musim (Trends & seasonality):** cards for the selected commodity (latest price, price variation within a year with its rank, median change before Eid and Christmas with "up in X of N years"), the weekly trend with the 28 days before Eid/Christmas highlighted, the seasonal pattern, and a table by year. Filters: commodity, market type, city.
- **Kota & pasar (Cities & markets):** the modern vs traditional market price gap per commodity, and a heatmap of each city's gap from the 5-city average.

It uses the same style as the README charts and the interactive page: orange = up or more expensive, blue = down or cheaper, and colour only appears when the change is at least ±5%. Chart titles are short names; the method is explained on the interactive page through the **Metode ↗** link in the header.

Data sources and build notes: [`dashboard/README.md`](dashboard/README.md).

## Limitations

- **Geographic coverage:** only 5 cities. Jakarta is represented by Central Jakarta alone, and the regencies around Jakarta are not in PIHPS.
- **Price type:** averages from PIHPS sample markets, not wholesale prices or what a caterer actually pays. Modern-market prices are updated infrequently, so they move in steps.
- **Missing data:**
  - Some dates are empty, mostly 2022 public holidays.
  - Low-grade rice in Bekasi modern markets is missing for 1.5 years.
  - One data-entry error is excluded from the analysis. Details in [`docs/KUALITAS-DATA.md`](docs/KUALITAS-DATA.md).
- **Forecasting:**
  - Only 2 series, using price history alone.
  - Drivers of chili spikes, such as weather, harvests and distribution, are not included. A model that uses them would be a reasonable next step.
- **Data source:** the PIHPS JSON endpoint is not officially documented and may change. `src/ingest.py` also supports files from the site's manual Download button.

## How to run (Windows, PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # then set DATABASE_URL

python -m src.download      # PIHPS -> data/raw/*.json (about 1 hour, 50 files)
python -m src.ingest        # data/raw/ -> data/processed/food_prices.csv
python -m src.load_db       # CSV -> PostgreSQL: schema, star schema, dashboard views
python -m src.forecast      # forecasts + metrics + charts -> reports/
python -m src.build_site    # interactive web page -> site/index.html
```

[`.github/workflows/pages.yml`](.github/workflows/pages.yml) deploys `site/` to GitHub Pages whenever that folder changes on `main`.

The analysis queries (`sql/03_quality_checks.sql`, `sql/04_analysis.sql`) run in the Neon SQL Editor or any PostgreSQL client.

## Project structure

```
.
├── README.md / README.en.md
├── requirements.txt
├── .env.example         sample configuration (copy to .env)
├── docs/                work plan, data collection, data-quality notes
├── data/                raw (original, never edited), interim, processed — not committed
├── sql/                 01 schema, 02 transform, 03 quality checks, 04 analysis, 05 dashboard views
├── src/                 download, ingest, load_db, forecast, build_site, style (shared chart style)
├── dashboard/           Data Studio notes + public SSL certificate for the Neon connection
├── reports/             metrics and forecasts (CSV), figures/ charts
├── site/                interactive web page (built by build_site, deployed to GitHub Pages)
└── .github/workflows/   GitHub Pages deployment
```

## Data source

Price data: Bank Indonesia, National Strategic Food Price Information Centre (PIHPS).
