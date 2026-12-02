"""Forecasting harga mingguan 1-4 minggu ke depan (Minggu 4 di docs/RENCANA.md).

Keputusan desain (alasannya juga ada di README):
- Data MINGGUAN (rata-rata Senin-Jumat, minggu berakhir Jumat), bukan harian. Pertanyaan bisnisnya
  "2-4 minggu ke depan"; harga harian punya celah hari libur dan noise satu hari; musim tahunan
  jadi 52 periode. Minggu terakhir yang belum lengkap (< 3 hari data) dibuang; minggu kosong
  (libur Lebaran 2022) diisi interpolasi linear.
- Empat model:
    naive           harga minggu depan = harga minggu ini (baseline)
    seasonal naive  harga minggu depan = harga 52 minggu sebelumnya (baseline)
    ETS             exponential smoothing, tren teredam (damped), pada log harga
    ARIMA+Fourier   ARIMA pada log harga + suku sin/cos (K=2) untuk musim tahunan. Ini bentuk
                    SARIMA yang cocok untuk musim 52 minggu: SARIMA klasik butuh lag musiman 52
                    dan tidak stabil dengan data sekitar 5 tahun, Fourier cukup 4 parameter.
  Log dipakai karena perubahan harga bersifat persentase. exp(prediksi log) = median, cocok
  untuk MAE.
- Dua evaluasi:
    holdout   8 minggu terakhir disisihkan sebagai data uji (sesuai rencana).
    backtest  rolling origin: 52 titik awal terakhir, masing-masing memprediksi 1-4 minggu
              ke depan dengan model yang dilatih ulang. Uji 8 minggu hanya satu sampel masa
              depan; backtest memberi ukuran yang lebih stabil.
- Orde ARIMA dipilih dengan AIC hanya dari data SEBELUM periode backtest (tanpa kebocoran).
- Interval prediksi naive bersifat empiris: kuantil rasio aktual/prediksi per horizon di backtest
  (52 kesalahan nyata per horizon), tanpa asumsi distribusi normal.

Jalankan dari root proyek:  python -m src.forecast
Hasil: reports/forecast_metrics.csv, reports/forecast_holdout.csv, reports/forecast_next4w.csv,
       reports/forecast_next4w_interval.csv, reports/figures/*.png
"""
from __future__ import annotations

import itertools
import warnings

import numpy as np
import pandas as pd
from sqlalchemy import text

from src import style
from src.config import FIGURES_DIR, ROOT, get_engine

SERIES = [
    ("Cabai Merah Keriting", "Kota Jakarta Pusat", "traditional"),
    ("Beras Kualitas Medium I", "Kota Jakarta Pusat", "traditional"),
]
TEST_WEEKS = 8
HORIZON = 4               # pertanyaan bisnis: 2-4 minggu ke depan
BACKTEST_ORIGINS = 52     # backtest: 52 titik awal terakhir (sekitar setahun)
SEASON_WEEKS = 52
FOURIER_K = 2
MIN_DAYS_PER_WEEK = 3
REPORTS_DIR = ROOT / "reports"

MODELS = ["naive", "seasonal_naive", "ets", "arima_fourier"]
MODEL_LABELS = {
    "naive": "Naive",
    "seasonal_naive": "Seasonal naive",
    "ets": "ETS",
    "arima_fourier": "ARIMA + Fourier",
}

# Membaca v_daily_price (02_transform.sql): data di dq_exclusions sudah disaring.
SERIES_QUERY = text(
    """
    SELECT date, price
    FROM v_daily_price
    WHERE commodity = :commodity
      AND city = :city
      AND market_type = :market_type
    ORDER BY date
    """
)


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
def load_series(commodity: str, city: str, market_type: str = "traditional") -> pd.Series:
    """Ambil satu deret harga harian sebagai pd.Series dengan index tanggal."""
    with get_engine().connect() as conn:
        df = pd.read_sql(
            SERIES_QUERY,
            conn,
            params={"commodity": commodity, "city": city, "market_type": market_type},
            parse_dates=["date"],
        )
    if df.empty:
        raise ValueError(f"Tidak ada data untuk {commodity} / {city} / {market_type}")
    return df.set_index("date")["price"].astype(float)


def to_weekly(daily: pd.Series) -> pd.Series:
    """Rata-rata mingguan (minggu berakhir Jumat). Buang minggu terakhir yang belum lengkap,
    isi minggu kosong dengan interpolasi linear (jumlahnya disimpan di attrs)."""
    grouped = daily.resample("W-FRI")
    weekly, counts = grouped.mean(), grouped.count()
    while counts.iloc[-1] < MIN_DAYS_PER_WEEK:
        weekly, counts = weekly.iloc[:-1], counts.iloc[:-1]
    n_missing = int(weekly.isna().sum())
    weekly = weekly.interpolate("linear")
    weekly.attrs["n_interpolated"] = n_missing
    return weekly


def fourier_terms(index: pd.DatetimeIndex, k: int = FOURIER_K) -> pd.DataFrame:
    """Suku sin/cos untuk musim tahunan, berdasarkan hari ke-n dalam tahun (sejajar antar-tahun)."""
    t = index.day_of_year.to_numpy() / 365.25
    cols = {}
    for i in range(1, k + 1):
        cols[f"sin{i}"] = np.sin(2 * np.pi * i * t)
        cols[f"cos{i}"] = np.cos(2 * np.pi * i * t)
    return pd.DataFrame(cols, index=index)


def future_index(y: pd.Series, h: int) -> pd.DatetimeIndex:
    return pd.date_range(y.index[-1] + pd.Timedelta(weeks=1), periods=h, freq="W-FRI")


# ---------------------------------------------------------------------------
# Model: setiap fungsi menerima data latih y dan h, mengembalikan prediksi h minggu ke depan
# ---------------------------------------------------------------------------
def forecast_naive(y: pd.Series, h: int, **_) -> pd.Series:
    return pd.Series(y.iloc[-1], index=future_index(y, h))


def forecast_seasonal_naive(y: pd.Series, h: int, **_) -> pd.Series:
    # langkah ke-i (1..h) = nilai 52 minggu sebelum minggu target
    values = [y.iloc[len(y) - SEASON_WEEKS + i - 1] for i in range(1, h + 1)]
    return pd.Series(values, index=future_index(y, h))


def forecast_ets(y: pd.Series, h: int, **_) -> pd.Series:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    fit = ExponentialSmoothing(
        np.log(y.to_numpy()), trend="add", damped_trend=True, seasonal=None,
        initialization_method="estimated",
    ).fit()
    return pd.Series(np.exp(fit.forecast(h)), index=future_index(y, h))


def forecast_arima_fourier(y: pd.Series, h: int, order: tuple[int, int, int] = (1, 1, 1), **_) -> pd.Series:
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    idx = future_index(y, h)
    fit = SARIMAX(
        np.log(y.to_numpy()), exog=fourier_terms(y.index).to_numpy(), order=order, trend="n",
    ).fit(disp=False)
    return pd.Series(np.exp(fit.forecast(h, exog=fourier_terms(idx).to_numpy())), index=idx)


FORECASTERS = {
    "naive": forecast_naive,
    "seasonal_naive": forecast_seasonal_naive,
    "ets": forecast_ets,
    "arima_fourier": forecast_arima_fourier,
}


def select_arima_order(y: pd.Series) -> tuple[int, int, int]:
    """Pilih (p, 1, q) dengan AIC terkecil, p dan q dari 0..2, hanya dari data latih y."""
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    best, best_aic = (1, 1, 1), np.inf
    for p, q in itertools.product(range(3), range(3)):
        try:
            res = SARIMAX(np.log(y.to_numpy()), exog=fourier_terms(y.index).to_numpy(),
                          order=(p, 1, q), trend="n").fit(disp=False)
        except Exception:  # kombinasi yang gagal konvergen dilewati
            continue
        if res.aic < best_aic:
            best, best_aic = (p, 1, q), res.aic
    return best


# ---------------------------------------------------------------------------
# Metrik dan evaluasi
# ---------------------------------------------------------------------------
def mae(actual, predicted) -> float:
    return float(np.mean(np.abs(np.asarray(actual) - np.asarray(predicted))))


def mape(actual, predicted) -> float:
    actual, predicted = np.asarray(actual), np.asarray(predicted)
    return float(np.mean(np.abs((actual - predicted) / actual)) * 100)


def holdout(y: pd.Series, order) -> pd.DataFrame:
    """Latih dengan semua kecuali 8 minggu terakhir, prediksi 8 minggu itu sekaligus."""
    train, test = y.iloc[:-TEST_WEEKS], y.iloc[-TEST_WEEKS:]
    rows = []
    for model in MODELS:
        pred = FORECASTERS[model](train, TEST_WEEKS, order=order)
        for step, (date, actual) in enumerate(test.items(), start=1):
            rows.append({"model": model, "date": date, "step": step,
                         "actual": actual, "forecast": float(pred.loc[date])})
    return pd.DataFrame(rows)


def backtest(y: pd.Series, order) -> pd.DataFrame:
    """Rolling origin: untuk 52 titik awal terakhir, latih dengan data sampai titik itu,
    prediksi 1..HORIZON minggu ke depan."""
    n = len(y)
    rows = []
    for origin in range(n - HORIZON - BACKTEST_ORIGINS + 1, n - HORIZON + 1):
        train, target = y.iloc[:origin], y.iloc[origin:origin + HORIZON]
        for model in MODELS:
            pred = FORECASTERS[model](train, HORIZON, order=order)
            for step, (date, actual) in enumerate(target.items(), start=1):
                rows.append({"model": model, "origin": train.index[-1], "date": date, "step": step,
                             "actual": actual, "forecast": float(pred.loc[date])})
    return pd.DataFrame(rows)


def summarize(results: pd.DataFrame, evaluation: str, steps: list[int] | None = None) -> pd.DataFrame:
    """MAE dan MAPE per model, untuk semua langkah sekaligus dan per langkah (horizon)."""
    frames = []
    sel = results if steps is None else results[results.step.isin(steps)]
    overall = sel.groupby("model").apply(
        lambda g: pd.Series({"mae": mae(g.actual, g.forecast), "mape": mape(g.actual, g.forecast)}),
        include_groups=False,
    ).reset_index()
    overall["horizon"] = "all" if steps is None else f"1-{max(steps)}"
    frames.append(overall)
    per_step = sel.groupby(["model", "step"]).apply(
        lambda g: pd.Series({"mae": mae(g.actual, g.forecast), "mape": mape(g.actual, g.forecast)}),
        include_groups=False,
    ).reset_index().rename(columns={"step": "horizon"})
    per_step["horizon"] = per_step["horizon"].astype(str)
    frames.append(per_step)
    out = pd.concat(frames, ignore_index=True)
    naive_mae = out[out.model == "naive"].set_index("horizon")["mae"]
    out["rel_mae_vs_naive"] = out["mae"] / out["horizon"].map(naive_mae)
    out.insert(0, "evaluation", evaluation)
    return out


def naive_interval(y: pd.Series, bt: pd.DataFrame) -> pd.DataFrame:
    """Prediksi naive 1..HORIZON minggu ke depan + interval empiris 50% dan 80%.

    Interval = prediksi x kuantil rasio (aktual / prediksi) model naive di backtest, per horizon.
    Artinya: kalau kesalahannya seperti 52 minggu terakhir, 8 dari 10 kemungkinan harga ada di
    dalam pita 80%. Asumsinya kesalahan setahun ke depan mirip setahun terakhir.
    """
    ratio = bt[bt.model == "naive"].assign(ratio=lambda d: d.actual / d.forecast)
    q = ratio.groupby("step")["ratio"].quantile([0.10, 0.25, 0.75, 0.90]).unstack()
    point = forecast_naive(y, HORIZON)
    out = pd.DataFrame({"step": range(1, HORIZON + 1), "forecast": point.to_numpy()}, index=point.index)
    for col, qv in [("lower_80", 0.10), ("lower_50", 0.25), ("upper_50", 0.75), ("upper_80", 0.90)]:
        out[col] = out["forecast"] * q[qv].to_numpy()
    out.index.name = "week_ending"
    return out


# ---------------------------------------------------------------------------
# Grafik (gaya bersama di src/style.py)
# ---------------------------------------------------------------------------
def _pyplot():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": style.MPL_FONTS,
                         "axes.unicode_minus": False})
    return plt


def _style_axes(ax) -> None:
    from matplotlib.ticker import FuncFormatter

    ax.set_facecolor(style.SURFACE)
    ax.grid(axis="y", color=style.GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(style.GRID)
    ax.tick_params(colors=style.TEXT_2, labelsize=9, length=0, pad=6)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}".replace(",", ".")))


def _date_axis(ax, months: list[int], until=None) -> None:
    """Sumbu tanggal dengan nama bulan Indonesia; tahun ditulis di bawah Januari dan tick pertama.
    `until`: tidak ada tick setelah tanggal ini (ruang kosong untuk label tidak diberi tanggal)."""
    import matplotlib.dates as mdates
    from matplotlib.ticker import FuncFormatter

    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=months))
    if until is not None:
        ax.set_xticks([t for t in ax.get_xticks() if t <= mdates.date2num(pd.Timestamp(until))])

    def fmt(x, pos):
        d = mdates.num2date(x)
        label = style.MONTHS_ID[d.month - 1]
        return f"{label}\n{d.year}" if d.month == 1 or pos == 0 else label

    ax.xaxis.set_major_formatter(FuncFormatter(fmt))


def _header(fig, title: str, subtitle: str) -> None:
    """Judul berupa kesimpulan, subjudul berisi konteks dan definisi, sumber di pojok bawah."""
    fig.text(0.012, 0.968, title, ha="left", va="top", fontsize=16, fontweight="semibold",
             color=style.TEXT)
    fig.text(0.012, 0.893, subtitle, ha="left", va="top", fontsize=9.5, color=style.TEXT_2,
             linespacing=1.45)
    fig.text(0.012, 0.018, style.SOURCE_NOTE, ha="left", va="bottom", fontsize=7.5, color=style.TEXT_2)


def plot_next4w(y: pd.Series, fc: pd.DataFrame, commodity: str, city: str, path) -> None:
    """Fan chart: harga 2 tahun terakhir + prediksi naive 4 minggu dengan pita 50% dan 80%."""
    plt = _pyplot()
    blue = style.MODEL_COLORS["naive"]
    hist = y.iloc[-104:]
    last_date, last_val = y.index[-1], float(y.iloc[-1])
    x = [last_date, *fc.index]
    end = fc.iloc[-1]

    fig = plt.figure(figsize=(10, 5.8), facecolor=style.SURFACE)
    ax = fig.add_axes((0.065, 0.2, 0.78, 0.535))
    _style_axes(ax)
    ax.axvspan(last_date, fc.index[-1] + pd.Timedelta(days=5), color=style.SHADE, zorder=0, lw=0)
    ax.text(last_date + pd.Timedelta(days=5), 0.025, "Prediksi", transform=ax.get_xaxis_transform(),
            fontsize=8.5, color=style.TEXT_2, va="bottom")
    ax.fill_between(x, [last_val, *fc.lower_80], [last_val, *fc.upper_80], color=blue, alpha=0.16,
                    lw=0, label="Rentang 80%")
    ax.fill_between(x, [last_val, *fc.lower_50], [last_val, *fc.upper_50], color=blue, alpha=0.34,
                    lw=0, label="Rentang 50%")
    ax.plot(hist.index, hist.to_numpy(), color=style.TEXT, lw=2, label="Harga aktual (rata-rata mingguan)",
            solid_capstyle="round")
    ax.plot(x, [last_val, *fc.forecast], color=blue, lw=2, ls="--", label="Prediksi naive")
    ax.scatter([last_date], [last_val], s=42, color=style.TEXT, edgecolor=style.SURFACE, linewidth=2,
               zorder=5)

    # Puncak 2 tahun terakhir, di atas titiknya. Hanya kalau jauh dari titik terakhir dan jelas lebih
    # tinggi dari harga sekarang (untuk deret yang terus naik, "tertinggi" = harga sekarang, tidak informatif).
    peak_date = hist.idxmax()
    if (last_date - peak_date).days > 7 * 10 and hist.max() > 1.05 * last_val:
        ax.annotate(f"Tertinggi {style.rp(hist.max())} ({style.date_id(peak_date)})",
                    (peak_date, hist.max()), xytext=(0, 7), textcoords="offset points", ha="center",
                    va="bottom", fontsize=8, color=style.TEXT_2)

    # Label langsung di ujung kanan pita. Batas bawah dibulatkan ke bawah dan batas atas ke atas;
    # kelipatan pembulatan mengikuti lebar pita. Batas yang sama dengan prediksi tidak diberi label,
    # sisanya diberi jarak minimum supaya tidak bertumpuk.
    step = 100 if end.upper_80 - end.lower_80 >= 2000 else 10
    lower_txt, upper_txt = style.rp(end.lower_80, step, "down"), style.rp(end.upper_80, step, "up")
    labels = [(end.forecast, style.rp(end.forecast), blue, 9.5, "semibold")]
    for value, txt in [(end.upper_80, upper_txt), (end.lower_80, lower_txt)]:
        if abs(value - end.forecast) > 0.003 * end.forecast:
            labels.append((value, txt, style.TEXT_2, 8.5, "normal"))
    y_min, y_max = ax.get_ylim()
    gap, prev = 0.05 * (y_max - y_min), np.inf
    label_x = fc.index[-1] + pd.Timedelta(days=9)
    for value, txt, color, size, weight in sorted(labels, key=lambda t: -t[0]):
        pos = min(value, prev - gap)
        ax.text(label_x, pos, txt, fontsize=size, color=color, va="center", fontweight=weight)
        prev = pos
    ax.set_xlim(hist.index[0], fc.index[-1] + pd.Timedelta(days=5))
    _date_axis(ax, [1, 4, 7, 10])
    ax.set_ylabel("Rp/kg", color=style.TEXT_2, fontsize=9)

    name = style.short_commodity(commodity)
    place = city.replace("Kota ", "")
    _header(
        fig,
        f"{name}: sekitar {style.rp(last_val)}/kg dalam 4 minggu ke depan",
        f"Kalau kesalahannya seperti setahun terakhir, 8 dari 10 kemungkinan harga 4 minggu lagi ada di "
        f"{lower_txt}–{upper_txt}.\n"
        f"Prediksi = harga minggu terakhir (model naive, paling akurat di backtest). "
        f"Pita = kesalahan nyata di backtest 52 minggu.\n"
        f"Rata-rata mingguan, pasar tradisional {place}, data sampai {style.date_id(last_date)}.",
    )
    fig.legend(loc="lower left", bbox_to_anchor=(0.06, 0.055), ncol=4, frameon=False, fontsize=8.5,
               handlelength=2.2)
    fig.savefig(path, dpi=200, facecolor=style.SURFACE)
    plt.close(fig)


def _best(mapes: pd.Series) -> str:
    """Model dengan MAPE terkecil; kalau seri (dua desimal), urutan MODELS yang menang (naive dulu)."""
    return min(MODELS, key=lambda m: (round(mapes[m], 2), MODELS.index(m)))


def plot_evaluation(y: pd.Series, ho: pd.DataFrame, metrics: pd.DataFrame, commodity: str, city: str,
                    path) -> None:
    """Dua panel: hasil 8 minggu uji (kiri) vs MAPE backtest 52 minggu (kanan)."""
    plt = _pyplot()
    ho_mape = metrics[(metrics.evaluation == "holdout_8w") & (metrics.horizon == "all")].set_index("model").mape
    bt_mape = metrics[(metrics.evaluation == "backtest") & (metrics.horizon == "all")].set_index("model").mape
    best_ho, best_bt = _best(ho_mape), _best(bt_mape)
    bt_order = sorted(MODELS, key=lambda m: (round(bt_mape[m], 2), MODELS.index(m)))

    fig = plt.figure(figsize=(10.5, 5.9), facecolor=style.SURFACE)
    grid = fig.add_gridspec(1, 2, width_ratios=[1.7, 1], left=0.065, right=0.975, top=0.67, bottom=0.17,
                            wspace=0.33)
    ax1, ax2 = fig.add_subplot(grid[0]), fig.add_subplot(grid[1])

    # Kiri: 26 minggu konteks + 8 minggu uji.
    _style_axes(ax1)
    ctx = y.iloc[-(TEST_WEEKS + 26):]
    test_start, last_x = y.index[-TEST_WEEKS], y.index[-1]
    ax1.axvspan(test_start - pd.Timedelta(days=3), last_x + pd.Timedelta(days=3), color=style.SHADE,
                zorder=0, lw=0)
    # Label di atas bidang uji, di luar area garis, supaya tidak menimpa garis mana pun.
    ax1.text(test_start, 1.006, " 8 minggu uji", transform=ax1.get_xaxis_transform(), color=style.TEXT_2,
             fontsize=8, va="bottom")
    ax1.plot(ctx.index, ctx.to_numpy(), color=style.TEXT, lw=2.2, label="Aktual")
    for model in MODELS:
        r = ho[ho.model == model]
        ax1.plot(r.date, r.forecast, color=style.MODEL_COLORS[model], ls=style.MODEL_STYLES[model], lw=1.9,
                 label=MODEL_LABELS[model])
    # Label langsung + MAPE di ujung garis; ujung yang hampir sama digabung, lalu diberi jarak minimum.
    y_min, y_max = ax1.get_ylim()
    y_range = y_max - y_min
    ends = sorted((ho[ho.model == m].forecast.iloc[-1], m) for m in MODELS)
    groups: list[list] = []
    for value, model in ends:
        if groups and abs(value - groups[-1][0]) < 0.012 * y_range:
            groups[-1][1].append(model)
        else:
            groups.append([value, [model]])
    min_gap, last_pos = 0.05 * y_range, -np.inf
    for value, models in groups:
        pos = max(value, last_pos + min_gap)
        label = "  ·  ".join(f"{MODEL_LABELS[m]} {style.pct(ho_mape[m])}" for m in models)
        ax1.annotate(label, (last_x, pos), xytext=(7, 0), textcoords="offset points", va="center",
                     fontsize=8, color=style.TEXT_2,
                     fontweight="semibold" if best_ho in models else "normal")
        last_pos = pos
    ax1.set_xlim(ctx.index[0], last_x + pd.Timedelta(weeks=11))
    _date_axis(ax1, list(range(1, 13)), until=last_x)
    ax1.text(0, 1.16, f"Uji 8 minggu: {MODEL_LABELS[best_ho]} paling jitu", transform=ax1.transAxes,
             fontsize=11.5, fontweight="semibold", color=style.TEXT)
    ax1.text(0, 1.08, "Harga mingguan (Rp/kg) dan prediksi tiap model; angka = MAPE di 8 minggu uji",
             transform=ax1.transAxes, fontsize=8.5, color=style.TEXT_2)

    # Kanan: MAPE backtest, model terbaik di atas.
    ax2.set_facecolor(style.SURFACE)
    for i, model in enumerate(bt_order):
        ax2.barh(i, bt_mape[model], height=0.56, color=style.MODEL_COLORS[model])
        note = "  ← juara uji 8 minggu" if model == best_ho and best_ho != best_bt else ""
        ax2.text(bt_mape[model], i, f"  {style.pct(bt_mape[model])}{note}", va="center", fontsize=9,
                 color=style.TEXT, fontweight="semibold" if model == best_bt else "normal")
    ax2.set_yticks(range(len(bt_order)), [MODEL_LABELS[m] for m in bt_order])
    ax2.invert_yaxis()
    ax2.set_xlim(0, bt_mape.max() * (2.7 if best_ho != best_bt else 1.35))
    ax2.set_xticks([])
    for side in ("top", "right", "bottom", "left"):
        ax2.spines[side].set_visible(False)
    ax2.tick_params(axis="y", length=0, labelsize=9.5, colors=style.TEXT, pad=6)
    ax2.text(0, 1.16, f"Backtest 52 minggu: {MODEL_LABELS[best_bt]} paling akurat", transform=ax2.transAxes,
             fontsize=11.5, fontweight="semibold", color=style.TEXT)
    ax2.text(0, 1.08, "MAPE prediksi 1–4 minggu dari 52 titik awal", transform=ax2.transAxes, fontsize=8.5,
             color=style.TEXT_2)

    name = style.short_commodity(commodity)
    context = (f"{name}, pasar tradisional {city.replace('Kota ', '')}. "
               "MAPE = rata-rata kesalahan dalam persen, makin kecil makin baik.")
    if best_ho != best_bt:
        rank = bt_order.index(best_ho) + 1
        rank_text = "paling buruk" if rank == len(MODELS) else f"peringkat ke-{rank} dari {len(MODELS)}"
        title = "Satu jendela uji bisa menipu"
        subtitle = (f"{MODEL_LABELS[best_ho]} menang di 8 minggu uji, tapi {rank_text} di backtest 52 minggu. "
                    f"Model dinilai dari backtest, bukan dari satu jendela uji.\n{context}")
    else:
        title = f"{MODEL_LABELS[best_bt]} paling akurat di kedua uji"
        subtitle = f"Model yang lebih rumit tidak mengalahkan tebakan “harga minggu ini”.\n{context}"
    _header(fig, title, subtitle)
    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower left", bbox_to_anchor=(0.06, 0.055), ncol=5, frameon=False,
               fontsize=8.5, handlelength=2.4)
    fig.savefig(path, dpi=200, facecolor=style.SURFACE)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def slug(text_: str) -> str:
    return text_.lower().replace(" ", "_")


def main() -> None:
    # statsmodels memasang filter "always" untuk ConvergenceWarning saat diimpor, jadi impor dulu
    # baru abaikan. Peringatan ini muncul di sebagian kecil refit backtest; hasilnya tetap dipakai.
    from statsmodels.tools.sm_exceptions import ConvergenceWarning
    warnings.simplefilter("ignore", ConvergenceWarning)
    warnings.simplefilter("ignore", UserWarning)
    REPORTS_DIR.mkdir(exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    all_metrics, all_holdout, all_next, all_interval = [], [], [], []
    for commodity, city, market_type in SERIES:
        name = f"{commodity}, {city.replace('Kota ', '')}"
        y = to_weekly(load_series(commodity, city, market_type))
        # Orde ARIMA dipilih hanya dari data sebelum periode backtest.
        cutoff = len(y) - HORIZON - BACKTEST_ORIGINS + 1
        order = select_arima_order(y.iloc[:cutoff])
        print(f"\n{name}: {len(y)} minggu ({y.index[0].date()} s.d. {y.index[-1].date()}), "
              f"interpolasi {y.attrs['n_interpolated']} minggu, orde ARIMA {order}")

        ho = holdout(y, order)
        bt = backtest(y, order)
        metrics = pd.concat([
            summarize(ho, "holdout_8w"),
            summarize(ho, "holdout_8w", steps=list(range(1, HORIZON + 1))),
            summarize(bt, "backtest"),
        ], ignore_index=True)
        metrics.insert(1, "series", name)
        all_metrics.append(metrics)
        ho.insert(0, "series", name)
        all_holdout.append(ho)

        # Prediksi sungguhan 4 minggu ke depan dari seluruh data.
        nxt = pd.DataFrame({m: FORECASTERS[m](y, HORIZON, order=order) for m in MODELS})
        nxt.index.name = "week_ending"
        nxt = nxt.reset_index().melt(id_vars="week_ending", var_name="model", value_name="forecast")
        nxt.insert(0, "series", name)
        all_next.append(nxt)
        interval = naive_interval(y, bt)
        all_interval.append(interval.reset_index().assign(series=name))

        plot_next4w(y, interval, commodity, city, FIGURES_DIR / f"forecast_next4w_{slug(commodity)}.png")
        plot_evaluation(y, ho, metrics, commodity, city, FIGURES_DIR / f"evaluation_{slug(commodity)}.png")
        view = metrics[metrics.horizon.isin(["all", "1-4"])].pivot_table(
            index="model", columns=["evaluation", "horizon"], values="mape").round(2)
        print(view.to_string())

    metrics = pd.concat(all_metrics, ignore_index=True)
    metrics.to_csv(REPORTS_DIR / "forecast_metrics.csv", index=False, float_format="%.4f")
    pd.concat(all_holdout, ignore_index=True).to_csv(REPORTS_DIR / "forecast_holdout.csv", index=False,
                                                     float_format="%.2f")
    pd.concat(all_next, ignore_index=True).to_csv(REPORTS_DIR / "forecast_next4w.csv", index=False,
                                                  float_format="%.0f")
    interval = pd.concat(all_interval, ignore_index=True)
    interval = interval[["series", "week_ending", "step", "forecast", "lower_80", "lower_50", "upper_50",
                         "upper_80"]]
    interval.to_csv(REPORTS_DIR / "forecast_next4w_interval.csv", index=False, float_format="%.0f")
    print(f"\nTersimpan: CSV di {REPORTS_DIR} dan grafik di {FIGURES_DIR}")


if __name__ == "__main__":
    main()
