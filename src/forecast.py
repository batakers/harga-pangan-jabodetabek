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

Jalankan dari root proyek:  python -m src.forecast
Hasil: reports/forecast_metrics.csv, reports/forecast_holdout.csv, reports/forecast_next4w.csv,
       reports/figures/*.png
"""
from __future__ import annotations

import itertools
import warnings

import numpy as np
import pandas as pd
from sqlalchemy import text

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


# ---------------------------------------------------------------------------
# Grafik
# ---------------------------------------------------------------------------
# Palet kategorikal tervalidasi (dataviz skill, mode terang): biru, oranye, hijau toska, kuning.
# Kontras hijau toska/kuning < 3:1 di latar terang, jadi setiap garis diberi label langsung,
# gaya garis berbeda, dan angkanya tersedia di CSV.
COLORS = {"naive": "#2a78d6", "seasonal_naive": "#eb6834", "ets": "#1baf7a", "arima_fourier": "#eda100"}
STYLES = {"naive": "--", "seasonal_naive": ":", "ets": "-.", "arima_fourier": "-"}
SURFACE, TEXT, TEXT_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3de"


def _style_axes(ax) -> None:
    ax.set_facecolor(SURFACE)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT_2, labelsize=9)


def _rupiah(x, _pos=None) -> str:
    return f"{x:,.0f}".replace(",", ".")


def plot_holdout(y: pd.Series, results: pd.DataFrame, title: str, path) -> None:
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    history = y.iloc[-(TEST_WEEKS + 52):]
    test_start = y.index[-TEST_WEEKS]
    fig, ax = plt.subplots(figsize=(10, 4.8), facecolor=SURFACE)
    _style_axes(ax)
    ax.axvspan(test_start - pd.Timedelta(days=3), y.index[-1] + pd.Timedelta(days=3), color="#f0efec", zorder=0)
    ax.text(test_start, 0.98, " 8 minggu uji", transform=ax.get_xaxis_transform(), color=TEXT_2,
            fontsize=8, va="top")
    ax.plot(history.index, history.values, color=TEXT, linewidth=2, label="Aktual")
    last_x = history.index[-1]
    for model in MODELS:
        r = results[results.model == model]
        ax.plot(r.date, r.forecast, color=COLORS[model], linestyle=STYLES[model], linewidth=2,
                label=MODEL_LABELS[model])
    # Label langsung di ujung garis. Model dengan nilai akhir hampir sama (beda < 1 persen dari
    # rentang sumbu Y) digabung jadi satu label, lalu label diberi jarak minimum supaya tidak bertumpuk.
    y_min, y_max = ax.get_ylim()
    y_range = y_max - y_min
    ends = sorted((results[results.model == m].forecast.iloc[-1], m) for m in MODELS)
    groups: list[list] = []
    for value, model in ends:
        if groups and abs(value - groups[-1][0]) < 0.01 * y_range:
            groups[-1][1].append(model)
        else:
            groups.append([value, [model]])
    min_gap, last_pos = 0.045 * y_range, -np.inf
    for value, models in groups:
        pos = max(value, last_pos + min_gap)
        ax.annotate(" = ".join(MODEL_LABELS[m] for m in models), (last_x, pos), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=8, color=TEXT_2)
        last_pos = pos
    ax.yaxis.set_major_formatter(FuncFormatter(_rupiah))
    ax.set_ylabel("Rp/kg", color=TEXT_2, fontsize=9)
    ax.set_title(title, loc="left", color=TEXT, fontsize=12)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.08), frameon=False, fontsize=9, ncol=5)
    ax.set_xlim(history.index[0], last_x + pd.Timedelta(weeks=9))
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor=SURFACE)
    plt.close(fig)


def plot_backtest(metrics: pd.DataFrame, path) -> None:
    import matplotlib.pyplot as plt

    bt = metrics[(metrics.evaluation == "backtest") & (metrics.horizon.isin(["1", "2", "3", "4"]))]
    series_names = list(dict.fromkeys(bt.series))
    fig, axes = plt.subplots(1, len(series_names), figsize=(10, 4), facecolor=SURFACE)
    for ax, name in zip(np.atleast_1d(axes), series_names):
        _style_axes(ax)
        sub = bt[bt.series == name]
        for model in MODELS:
            r = sub[sub.model == model].sort_values("horizon")
            x = r.horizon.astype(int)
            ax.plot(x, r.mape, color=COLORS[model], linestyle=STYLES[model], linewidth=2,
                    marker="o", markersize=5, label=MODEL_LABELS[model])
        same = sub[sub.model == "naive"].sort_values("horizon").mape.to_numpy()
        other = sub[sub.model == "ets"].sort_values("horizon").mape.to_numpy()
        if np.allclose(same, other, atol=0.05):
            ax.text(0.98, 0.02, "Garis ETS menutupi Naive (hasilnya sama)", transform=ax.transAxes,
                    ha="right", va="bottom", fontsize=8, color=TEXT_2)
        ax.set_xticks([1, 2, 3, 4])
        ax.set_xlabel("Minggu ke depan", color=TEXT_2, fontsize=9)
        ax.set_ylabel("MAPE (persen)", color=TEXT_2, fontsize=9)
        ax.set_title(name, loc="left", color=TEXT, fontsize=11)
        ax.set_ylim(bottom=0)
    handles, labels = np.atleast_1d(axes)[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=len(MODELS), frameon=False, fontsize=9)
    fig.suptitle("Backtest 52 minggu terakhir: rata-rata kesalahan per horizon (makin rendah makin baik)",
                 x=0.01, ha="left", color=TEXT, fontsize=11)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(path, dpi=150, facecolor=SURFACE)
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

    all_metrics, all_holdout, all_next = [], [], []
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

        plot_holdout(y, ho, f"{name} (pasar tradisional): prediksi 8 minggu uji",
                     FIGURES_DIR / f"forecast_{slug(commodity)}.png")
        view = metrics[metrics.horizon.isin(["all", "1-4"])].pivot_table(
            index="model", columns=["evaluation", "horizon"], values="mape").round(2)
        print(view.to_string())

    metrics = pd.concat(all_metrics, ignore_index=True)
    metrics.to_csv(REPORTS_DIR / "forecast_metrics.csv", index=False, float_format="%.4f")
    pd.concat(all_holdout, ignore_index=True).to_csv(REPORTS_DIR / "forecast_holdout.csv", index=False,
                                                     float_format="%.2f")
    pd.concat(all_next, ignore_index=True).to_csv(REPORTS_DIR / "forecast_next4w.csv", index=False,
                                                  float_format="%.0f")
    plot_backtest(metrics, FIGURES_DIR / "backtest_mape.png")
    print(f"\nTersimpan: {REPORTS_DIR / 'forecast_metrics.csv'} dan grafik di {FIGURES_DIR}")


if __name__ == "__main__":
    main()
