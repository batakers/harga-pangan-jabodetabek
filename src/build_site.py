"""Halaman web interaktif: temuan proyek dalam satu halaman, grafik Plotly yang bisa di-hover dan dipilih.

Hasil: site/index.html, satu file statis (data tertanam, plotly.js dari CDN). Di-host di GitHub Pages
lewat .github/workflows/pages.yml setiap kali folder site/ berubah di branch main.

Kenapa file statis, bukan aplikasi yang query database langsung (misalnya Streamlit)?
- GitHub Pages gratis dan tidak butuh server yang menyala: tautan dibuka, halaman langsung tampil.
- Kredensial database tidak perlu disimpan di server publik.
- Dashboard Data Studio sudah menjadi versi "live" untuk eksplorasi; halaman ini menceritakan temuan.
Konsekuensinya: data di halaman ini snapshot. Jalankan ulang script ini setelah data diperbarui.

Metode tiap grafik sama dengan sql/04_analysis.sql dan view di sql/05_dashboard_views.sql:
perbandingan kota di hari yang sama (Q5), selisih pasar dari pasangan harga di hari dan kota yang
sama (Q4), indeks musiman terhadap moving average 2x12 (v_seasonal_index). Semua angka rata-rata
5 kota, pasar tradisional, kecuali disebut lain. Gaya visual sama dengan grafik README (src/style.py).

Jalankan dari root proyek, setelah load_db dan forecast:
    python -m src.build_site
"""
from __future__ import annotations

import json
import math
from string import Template

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from plotly.offline import get_plotlyjs_version
from sqlalchemy import text

from src import style
from src.config import ROOT, get_engine
from src.forecast import MODEL_LABELS, MODELS, REPORTS_DIR, SERIES, load_series, to_weekly

SITE_DIR = ROOT / "site"
REPO_URL = "https://github.com/batakers/harga-pangan-jabodetabek"
DASHBOARD_URL = "https://datastudio.google.com/reporting/4c19decc-894d-482c-9d4b-63d30e3733ec"
FONT = "Inter, 'Segoe UI', system-ui, -apple-system, Roboto, sans-serif"
BLUE, ORANGE = style.CATEGORICAL[0], style.CATEGORICAL[1]
NEUTRAL = "#efeeea"
# Divergen: dua warna + titik tengah abu-abu netral. Biru = lebih murah / di bawah normal,
# oranye = lebih mahal / di atas normal.
DIVERGING = [[0.0, BLUE], [0.5, NEUTRAL], [1.0, ORANGE]]
CONFIG = {"displaylogo": False, "responsive": True, "displayModeBar": False}
MARKET_LABELS = {"traditional": "Pasar tradisional", "modern": "Pasar modern"}
DEFAULT_COMMODITY = "Cabai Rawit Merah"

# ---------------------------------------------------------------------------
# Query (tanpa tanda persen di SQL: sqlalchemy/psycopg membacanya sebagai placeholder)
# ---------------------------------------------------------------------------
Q_SUMMARY = """
SELECT COUNT(*) AS n_prices, MIN(date) AS first_date, MAX(date) AS last_date,
       COUNT(DISTINCT commodity) AS n_commodities, COUNT(DISTINCT city) AS n_cities
FROM v_daily_price
"""

# Perubahan 30 hari = total harga terakhir / total harga 30 hari lalu (kota yang punya keduanya),
# sama dengan field terhitung change_30d di dashboard.
Q_LATEST = """
SELECT commodity, commodity_group,
       AVG(latest_price) AS latest_price,
       SUM(latest_price) FILTER (WHERE prev_price IS NOT NULL) / SUM(prev_price) * 100 - 100 AS change_30d
FROM v_latest_price
WHERE market_type = 'traditional'
GROUP BY commodity, commodity_group
"""

Q_VOLATILITY = """
SELECT commodity, year, AVG(cv_pct) AS cv_pct
FROM v_volatility_yearly
WHERE market_type = 'traditional'
GROUP BY commodity, year
"""

Q_SEASON = """
SELECT commodity, month, AVG(seasonal_index) AS seasonal_index
FROM v_seasonal_index
WHERE market_type = 'traditional'
GROUP BY commodity, month
"""

# Rata-rata mingguan per kota dulu, lalu rata-rata antarkota: kota dengan lebih banyak hari data
# tidak mendapat bobot lebih besar.
Q_WEEKLY = """
WITH city_week AS (
    SELECT date_trunc('week', date)::date AS week, commodity, market_type, city,
           AVG(price) AS price, COUNT(*) AS n_days
    FROM v_daily_price
    GROUP BY 1, 2, 3, 4
)
SELECT week, commodity, market_type, AVG(price) AS price, MAX(n_days) AS n_days
FROM city_week
GROUP BY 1, 2, 3
ORDER BY 1
"""

Q_EVENTS = "SELECT event, year, event_date FROM ref_event ORDER BY event_date"

Q_EVENT_EFFECT = """
SELECT event_label, year, commodity, AVG(change_pct) AS change_pct
FROM v_event_effect
WHERE market_type = 'traditional'
GROUP BY event_label, year, commodity
"""

# Q5: harga relatif terhadap rata-rata 5 kota di hari yang sama, hanya hari dengan kelima kota.
Q_CITY = """
WITH relative AS (
    SELECT date, commodity, city,
           price / AVG(price) OVER (PARTITION BY commodity, date) AS rel_price,
           COUNT(*) OVER (PARTITION BY commodity, date)            AS n_cities
    FROM v_daily_price
    WHERE market_type = 'traditional'
)
SELECT commodity, city,
       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY rel_price) * 100 - 100 AS median_rel_pct
FROM relative
WHERE n_cities = 5
GROUP BY commodity, city
"""

# Q4: selisih modern vs tradisional dari pasangan harga di tanggal, komoditas, dan kota yang sama.
Q_MARKET = """
WITH paired AS (
    SELECT date, commodity, city,
           MAX(price) FILTER (WHERE market_type = 'traditional') AS traditional_price,
           MAX(price) FILTER (WHERE market_type = 'modern')      AS modern_price
    FROM v_daily_price
    GROUP BY date, commodity, city
)
SELECT commodity,
       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY modern_price / traditional_price) * 100 - 100
           AS median_gap_pct,
       COUNT(*) AS n_pairs
FROM paired
WHERE traditional_price IS NOT NULL AND modern_price IS NOT NULL
GROUP BY commodity
"""


def load_data() -> dict[str, pd.DataFrame]:
    queries = {
        "summary": Q_SUMMARY, "latest": Q_LATEST, "volatility": Q_VOLATILITY, "season": Q_SEASON,
        "weekly": Q_WEEKLY, "events": Q_EVENTS, "event_effect": Q_EVENT_EFFECT, "city": Q_CITY,
        "market": Q_MARKET,
    }
    with get_engine().connect() as conn:
        data = {name: pd.read_sql(text(sql), conn) for name, sql in queries.items()}
    for df in data.values():
        if "commodity" in df:
            df["short"] = df["commodity"].map(style.short_commodity)
    return data


# ---------------------------------------------------------------------------
# Grafik
# ---------------------------------------------------------------------------
def _layout(fig: go.Figure, height: int, **kwargs) -> go.Figure:
    """Tata letak bersama: font, warna sumbu, hover, pemisah angka Indonesia (desimal koma, ribuan titik)."""
    margin = kwargs.pop("margin", dict(l=8, r=24, t=8, b=8))
    fig.update_layout(
        height=height, font=dict(family=FONT, size=13, color=style.TEXT_2),
        paper_bgcolor="#ffffff", plot_bgcolor="#ffffff", separators=",.", margin=margin,
        hoverlabel=dict(bgcolor="#ffffff", bordercolor=style.GRID, font=dict(family=FONT, size=12.5, color=style.TEXT)),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0, font=dict(color=style.TEXT)),
        **kwargs,
    )
    fig.update_xaxes(gridcolor=style.GRID, zeroline=False, showline=False, ticks="", automargin=True)
    fig.update_yaxes(gridcolor=style.GRID, zeroline=False, showline=False, ticks="", automargin=True)
    return fig


def _padded_range(values, left: float = 0.22, right: float = 0.16) -> list[float]:
    """Rentang sumbu x dengan ruang ekstra untuk label di ujung batang (termasuk batang negatif,
    yang labelnya di kiri dan bisa menabrak nama kategori di sumbu y)."""
    lo, hi = min(min(values), 0), max(max(values), 0)
    span = hi - lo
    return [lo - (left if lo < 0 else 0.02) * span, hi + right * span]


def _end_labels(x_values, y_values, texts, pad: float, **trace_kwargs) -> go.Scatter:
    """Label teks di kanan titik terjauh tiap baris, supaya tidak tertimpa titik atau penanda lain."""
    return go.Scatter(x=[x + pad for x in x_values], y=list(y_values), text=list(texts), mode="text",
                      textposition="middle right", textfont=dict(color=style.TEXT, size=12),
                      hoverinfo="skip", showlegend=False, cliponaxis=False, **trace_kwargs)


def _signed_text(values, decimals: int = 0) -> list[str]:
    """Label sel/batang: '+39', '−22', kosong kalau dibulatkan nol (tidak ada '-0')."""
    out = []
    for v in values:
        r = round(v, decimals)
        out.append("" if r == 0 else (f"{r:+.{decimals}f}".replace(".", ",").replace("-", "−")))
    return out


def fig_change(latest: pd.DataFrame) -> go.Figure:
    d = latest.sort_values("change_30d")
    fig = go.Figure(go.Bar(
        x=d.change_30d, y=d.short, orientation="h",
        marker=dict(color=[ORANGE if v > 0 else BLUE for v in d.change_30d]),
        text=[style.pct(v, 1, sign=True) for v in d.change_30d], textposition="outside", cliponaxis=False,
        textfont=dict(color=style.TEXT, size=12),
        customdata=d.latest_price,
        hovertemplate="<b>%{y}</b><br>Harga terakhir: Rp%{customdata:,.0f}/kg"
                      "<br>Perubahan 30 hari: %{x:+.1f}%<extra></extra>",
    ))
    _layout(fig, 26 * len(d) + 40, bargap=0.35, barcornerradius=4)
    fig.update_xaxes(ticksuffix="%", zeroline=True, zerolinecolor=style.TEXT_2, zerolinewidth=1,
                     range=_padded_range(d.change_30d))
    return fig


def fig_volatility(vol: pd.DataFrame) -> go.Figure:
    avg = vol.groupby(["commodity", "short"], as_index=False).cv_pct.mean().sort_values("cv_pct")
    row_max = vol.groupby("short").cv_pct.max().reindex(avg.short)
    fig = go.Figure()
    fig.add_bar(x=avg.cv_pct, y=avg.short, orientation="h", name="Rata-rata 2022–2026",
                marker=dict(color=BLUE, opacity=0.85),
                hovertemplate="<b>%{y}</b><br>Rata-rata CV: %{x:.1f}%<extra></extra>")
    fig.add_scatter(x=vol.cv_pct, y=vol.short, mode="markers", name="Per tahun",
                    marker=dict(color=style.TEXT, size=7, opacity=0.55, line=dict(color="#ffffff", width=1)),
                    customdata=vol.year,
                    hovertemplate="<b>%{y}</b> · %{customdata}<br>CV: %{x:.1f}%<extra></extra>")
    fig.add_trace(_end_labels(row_max.to_numpy(), avg.short, [f"{v:.0f}%" for v in avg.cv_pct],
                              pad=0.012 * row_max.max()))
    _layout(fig, 26 * len(avg) + 70, bargap=0.4, barcornerradius=4)
    fig.update_yaxes(categoryorder="array", categoryarray=list(avg.short))
    fig.update_xaxes(ticksuffix="%", range=[0, row_max.max() * 1.12])
    return fig


def fig_season(season: pd.DataFrame) -> go.Figure:
    pivot = season.pivot_table(index="short", columns="month", values="seasonal_index") - 100
    order = (pivot.max(axis=1) - pivot.min(axis=1)).sort_values().index   # paling bermusim di atas
    z = pivot.loc[order]
    lim = math.ceil(z.abs().to_numpy().max() / 5) * 5
    months_full = [[m for m in style.MONTHS_ID_FULL] for _ in range(len(z))]
    fig = go.Figure(go.Heatmap(
        z=z.to_numpy(), x=style.MONTHS_ID, y=list(z.index), colorscale=DIVERGING, zmid=0, zmin=-lim, zmax=lim,
        text=[_signed_text(row) for row in z.to_numpy()], texttemplate="%{text}",
        textfont=dict(size=11, color=style.TEXT), xgap=2, ygap=2, customdata=months_full,
        hovertemplate="<b>%{y}</b> · %{customdata}<br>%{z:+.1f}% dibanding tren 12 bulan<extra></extra>",
        colorbar=dict(ticksuffix="%", thickness=10, len=0.55, outlinewidth=0, tickfont=dict(size=11)),
    ))
    _layout(fig, 26 * len(z) + 60)
    fig.update_xaxes(side="top", showgrid=False)
    fig.update_yaxes(showgrid=False)
    return fig


def fig_trend(weekly: pd.DataFrame, events: pd.DataFrame,
              group_of: dict[str, str]) -> tuple[go.Figure, list[tuple[str, list[str]]]]:
    """Garis mingguan tradisional vs modern untuk semua komoditas; yang tampil dipilih lewat <select>.
    Mengembalikan juga daftar (kelompok, komoditas) untuk <optgroup> di dropdown."""
    weekly = weekly.copy()
    # Minggu terakhir yang baru berisi 1-2 hari data dibuang (rata-ratanya belum mewakili seminggu).
    last_week = weekly.week.max()
    if weekly.loc[weekly.week == last_week, "n_days"].max() < 3:
        weekly = weekly[weekly.week < last_week]
    weekly["week_str"] = pd.to_datetime(weekly.week).dt.strftime("%Y-%m-%d")
    fig = go.Figure()
    groups: dict[str, list[str]] = {}
    for commodity in sorted(weekly.commodity.unique()):
        groups.setdefault(group_of[commodity], []).append(commodity)
        for market in ["traditional", "modern"]:
            d = weekly[(weekly.commodity == commodity) & (weekly.market_type == market)]
            if d.empty:
                continue
            fig.add_scatter(
                x=d.week_str, y=d.price.round(0), mode="lines", name=MARKET_LABELS[market], meta=commodity,
                visible=commodity == DEFAULT_COMMODITY,
                line=dict(color=style.MARKET_COLORS[market], width=2.2 if market == "traditional" else 1.8),
                hovertemplate="Rp%{y:,.0f}/kg<extra>%{fullData.name}</extra>",
            )
    shapes, notes = [], []
    for e in events.itertuples():
        start = pd.Timestamp(e.event_date) - pd.Timedelta(days=28)
        lebaran = e.event == "lebaran"
        shapes.append(dict(type="rect", xref="x", yref="paper", x0=start, x1=e.event_date, y0=0, y1=1,
                           fillcolor="#e3ddd0" if lebaran else style.SHADE, line_width=0, layer="below"))
        notes.append(dict(x=e.event_date, y=1.0, xref="x", yref="paper", text="Lebaran" if lebaran else "Natal",
                          showarrow=False, xanchor="right", yanchor="bottom", font=dict(size=10, color=style.TEXT_2)))
    _layout(fig, 480, hovermode="x unified", shapes=shapes, annotations=notes,
            margin=dict(l=8, r=16, t=30, b=8))
    fig.update_layout(legend=dict(y=1.08))
    fig.update_yaxes(tickprefix="Rp", tickformat=",.0f", rangemode="normal")
    fig.update_xaxes(
        showgrid=False, hoverformat="%d %b %Y",
        rangeslider=dict(visible=True, thickness=0.07, bgcolor=style.SURFACE, bordercolor=style.GRID),
        rangeselector=dict(
            buttons=[dict(count=6, label="6 bln", step="month", stepmode="backward"),
                     dict(count=1, label="1 thn", step="year", stepmode="backward"),
                     dict(count=2, label="2 thn", step="year", stepmode="backward"),
                     dict(step="all", label="Semua")],
            x=1, xanchor="right", y=1.08, bgcolor=style.SURFACE, activecolor="#dbe7f7",
            font=dict(size=12, color=style.TEXT)),
    )
    group_list = [(g, sorted(cs)) for g, cs in sorted(groups.items())]
    return fig, group_list


def fig_events(effect: pd.DataFrame) -> tuple[go.Figure, dict[str, list[str]]]:
    """Per acara: titik = tiap tahun, berlian = rata-rata. Acara dipilih lewat tombol."""
    fig = go.Figure()
    orders: dict[str, list[str]] = {}
    events = ["Menjelang Lebaran", "Menjelang Natal"]
    for event in events:
        d = effect[effect.event_label == event]
        stats = d.groupby("short").change_pct.agg(mean="mean", n="count", n_up=lambda s: int((s > 0).sum()))
        stats = stats.sort_values("mean")
        orders[event] = list(stats.index)
        visible = event == events[0]
        fig.add_scatter(x=d.change_pct, y=d.short, mode="markers", name="Tiap tahun", meta=event, visible=visible,
                        marker=dict(color=style.TEXT_2, size=7, opacity=0.5), customdata=d.year,
                        hovertemplate="<b>%{y}</b> · %{customdata}<br>%{x:+.1f}%<extra></extra>")
        fig.add_scatter(x=stats["mean"], y=stats.index, mode="markers", name="Rata-rata", meta=event,
                        visible=visible,
                        marker=dict(symbol="diamond", color=BLUE, size=12, line=dict(color="#ffffff", width=1.5)),
                        customdata=list(zip(stats.n_up, stats.n)),
                        hovertemplate="<b>%{y}</b><br>Rata-rata: %{x:+.1f}%<br>Naik di %{customdata[0]} dari "
                                      "%{customdata[1]} tahun<extra></extra>")
    _layout(fig, 26 * len(orders[events[0]]) + 70)
    fig.update_yaxes(categoryorder="array", categoryarray=orders[events[0]])
    fig.update_xaxes(ticksuffix="%", zeroline=True, zerolinecolor=style.TEXT_2, zerolinewidth=1)
    return fig, orders


def fig_city(city: pd.DataFrame) -> go.Figure:
    # Nama kota dua baris ("Jakarta<br>Pusat") supaya label sumbu tetap tegak di kartu setengah lebar.
    pivot = city.assign(city=city.city.str.replace("Kota ", "").str.replace(" ", "<br>")).pivot_table(
        index="short", columns="city", values="median_rel_pct")
    pivot = pivot[pivot.mean().sort_values(ascending=False).index]               # termahal di kiri
    pivot = pivot.loc[(pivot.max(axis=1) - pivot.min(axis=1)).sort_values().index]  # beda terbesar di atas
    lim = math.ceil(pivot.abs().to_numpy().max() / 5) * 5
    fig = go.Figure(go.Heatmap(
        z=pivot.to_numpy(), x=list(pivot.columns), y=list(pivot.index), colorscale=DIVERGING, zmid=0,
        zmin=-lim, zmax=lim, text=[_signed_text(row) for row in pivot.to_numpy()], texttemplate="%{text}",
        textfont=dict(size=11.5, color=style.TEXT), xgap=2, ygap=2,
        hovertemplate="<b>%{y}</b> · %{x}<br>%{z:+.1f}% dibanding rata-rata 5 kota di hari yang sama"
                      "<extra></extra>",
        colorbar=dict(ticksuffix="%", thickness=10, len=0.55, outlinewidth=0, tickfont=dict(size=11)),
    ))
    _layout(fig, 26 * len(pivot) + 70)
    fig.update_xaxes(side="top", showgrid=False, tickangle=0)
    fig.update_yaxes(showgrid=False)
    return fig


def fig_market(market: pd.DataFrame) -> go.Figure:
    d = market.sort_values("median_gap_pct")
    fig = go.Figure(go.Bar(
        x=d.median_gap_pct, y=d.short, orientation="h",
        marker=dict(color=[ORANGE if v > 0 else BLUE for v in d.median_gap_pct]),
        text=[style.pct(v, 0, sign=True) for v in d.median_gap_pct], textposition="outside", cliponaxis=False,
        textfont=dict(color=style.TEXT, size=12), customdata=d.n_pairs,
        hovertemplate="<b>%{y}</b><br>Pasar modern %{x:+.1f}% dibanding tradisional"
                      "<br>(median dari %{customdata:,.0f} pasangan harga)<extra></extra>",
    ))
    _layout(fig, 26 * len(d) + 60, bargap=0.35, barcornerradius=4)
    fig.update_xaxes(ticksuffix="%", zeroline=True, zerolinecolor=style.TEXT_2, zerolinewidth=1,
                     range=_padded_range(d.median_gap_pct, left=0.12))
    return fig


def _series_key(commodity: str) -> str:
    return style.short_commodity(commodity)


def fig_forecast(interval: pd.DataFrame) -> go.Figure:
    """Fan chart per deret: 2 tahun terakhir + prediksi naive dengan pita 50%/80% (dari backtest)."""
    fig = go.Figure()
    shapes = []
    for i, (commodity, city, market_type) in enumerate(SERIES):
        key, visible = _series_key(commodity), i == 0
        # 26 minggu riwayat: cukup untuk konteks, dan kipas 4 minggu tetap cukup lebar untuk dibaca.
        y = to_weekly(load_series(commodity, city, market_type)).iloc[-26:]
        name = f"{commodity}, {city.replace('Kota ', '')}"
        fc = interval[interval.series == name].sort_values("step")
        last_date, last_val = y.index[-1], float(y.iloc[-1])
        x = [last_date.strftime("%Y-%m-%d")] + list(fc.week_ending)
        band = lambda col: [last_val] + list(fc[col])  # noqa: E731
        common = dict(meta=key, visible=visible, mode="lines", hoverinfo="skip")
        fig.add_scatter(x=x, y=band("upper_80"), line=dict(width=0), showlegend=False, **common)
        fig.add_scatter(x=x, y=band("lower_80"), line=dict(width=0), fill="tonexty",
                        fillcolor="rgba(42,120,214,0.16)", name="Rentang 80%", **common)
        fig.add_scatter(x=x, y=band("upper_50"), line=dict(width=0), showlegend=False, **common)
        fig.add_scatter(x=x, y=band("lower_50"), line=dict(width=0), fill="tonexty",
                        fillcolor="rgba(42,120,214,0.34)", name="Rentang 50%", **common)
        fig.add_scatter(x=y.index.strftime("%Y-%m-%d"), y=y.round(0), mode="lines", name="Harga aktual",
                        meta=key, visible=visible, line=dict(color=style.TEXT, width=2.2),
                        hovertemplate="Aktual: Rp%{y:,.0f}<extra></extra>")
        custom = [[last_val] * 4] + fc[["lower_50", "upper_50", "lower_80", "upper_80"]].round(0).values.tolist()
        fig.add_scatter(x=x, y=[last_val] + list(fc.forecast), mode="lines+markers", name="Prediksi naive",
                        meta=key, visible=visible, line=dict(color=BLUE, width=2.2, dash="dash"),
                        marker=dict(size=6, color=BLUE), customdata=custom,
                        hovertemplate="Prediksi: Rp%{y:,.0f}<br>50%: Rp%{customdata[0]:,.0f}–Rp%{customdata[1]:,.0f}"
                                      "<br>80%: Rp%{customdata[2]:,.0f}–Rp%{customdata[3]:,.0f}<extra></extra>")
        if i == 0:
            shapes.append(dict(type="rect", xref="x", yref="paper", x0=x[0], x1=x[-1], y0=0, y1=1,
                               fillcolor=style.SHADE, line_width=0, layer="below"))
    _layout(fig, 440, hovermode="x unified", shapes=shapes,
            annotations=[dict(x=1, y=1, xref="paper", yref="paper", text="Prediksi 4 minggu", showarrow=False,
                              xanchor="right", yanchor="bottom", font=dict(size=11, color=style.TEXT_2))],
            margin=dict(l=8, r=16, t=30, b=8))
    fig.update_layout(legend=dict(y=1.06))
    fig.update_yaxes(tickprefix="Rp", tickformat=",.0f")
    fig.update_xaxes(showgrid=False, hoverformat="%d %b %Y")
    return fig


def fig_models(metrics: pd.DataFrame) -> tuple[go.Figure, dict[str, list[str]]]:
    """Batang = MAPE backtest 52 minggu per model; berlian = MAPE di 8 minggu uji."""
    fig = go.Figure()
    orders: dict[str, list[str]] = {}
    for i, (commodity, city, _market) in enumerate(SERIES):
        key, visible = _series_key(commodity), i == 0
        name = f"{commodity}, {city.replace('Kota ', '')}"
        m = metrics[(metrics.series == name) & (metrics.horizon == "all")]
        bt = m[m.evaluation == "backtest"].set_index("model").mape
        ho = m[m.evaluation == "holdout_8w"].set_index("model").mape
        order = sorted(MODELS, key=lambda mo: (round(bt[mo], 2), MODELS.index(mo)), reverse=True)
        labels = [MODEL_LABELS[mo] for mo in order]
        orders[key] = labels
        fig.add_bar(x=[bt[mo] for mo in order], y=labels, orientation="h", meta=key, visible=visible,
                    name="Backtest 52 minggu", marker=dict(color=[style.MODEL_COLORS[mo] for mo in order]),
                    showlegend=False, hovertemplate="<b>%{y}</b><br>Backtest 52 minggu: %{x:.2f}%<extra></extra>")
        fig.add_scatter(x=[ho[mo] for mo in order], y=labels, mode="markers", meta=key, visible=visible,
                        name="Uji 8 minggu", marker=dict(symbol="diamond", size=12, color=style.TEXT,
                                                         line=dict(color="#ffffff", width=1.5)),
                        hovertemplate="<b>%{y}</b><br>Uji 8 minggu: %{x:.2f}%<extra></extra>")
        far = [max(bt[mo], ho[mo]) for mo in order]
        fig.add_trace(_end_labels(far, labels, [f"backtest {style.pct(bt[mo])}" for mo in order],
                                  pad=0.015 * max(far), meta=key, visible=visible))
    _layout(fig, 270, bargap=0.38, barcornerradius=4)
    fig.update_yaxes(categoryorder="array", categoryarray=orders[_series_key(SERIES[0][0])])
    fig.update_xaxes(ticksuffix="%", rangemode="tozero")
    return fig, orders


# ---------------------------------------------------------------------------
# Halaman
# ---------------------------------------------------------------------------
def _div(fig: go.Figure, div_id: str, label: str, config: dict | None = None) -> str:
    html = pio.to_html(fig, full_html=False, include_plotlyjs=False, div_id=div_id, config=config or CONFIG)
    return f'<div class="chart" role="img" aria-label="{label}">{html}</div>'


def _kpis(data: dict[str, pd.DataFrame]) -> dict[str, str]:
    """Angka besar di bagian atas, dihitung dari data (bukan diketik), supaya tetap benar setelah data diperbarui."""
    vol = data["volatility"].groupby("short").cv_pct.mean()
    season = data["season"].assign(dev=lambda d: d.seasonal_index - 100).groupby(["short", "month"]).dev.mean()
    s_name, s_month = season.idxmax()
    # Lebaran: di antara komoditas yang naik SETIAP tahun, pilih yang kenaikan terkecilnya paling besar
    # (kenaikan yang "pasti terjadi"). Rata-rata saja menyesatkan: bawang merah +17 persen didominasi
    # 2025 (+56) dan bertepatan dengan musim mahalnya (lihat Q3 di sql/04_analysis.sql).
    effect = data["event_effect"]
    leb = effect[effect.event_label == "Menjelang Lebaran"].groupby("short").change_pct.agg(
        mean="mean", worst="min", n="count", n_up=lambda s: int((s > 0).sum()))
    leb_consistent = leb[leb.n_up == leb.n].sort_values("worst", ascending=False)
    market = data["market"].set_index("short").median_gap_pct
    lb = leb_consistent.iloc[0]
    return {
        "kpi1_num": f"{vol.max():.0f}%".replace(".", ","),
        "kpi1_lbl": f"variasi harga {vol.idxmax().lower()} dalam setahun, tertinggi dari 21 bahan pokok",
        "kpi2_num": style.pct(season.max(), 0, sign=True),
        "kpi2_lbl": f"{s_name.lower()} di bulan {style.MONTHS_ID_FULL[s_month - 1]} dibanding tren 12 bulan",
        "kpi3_num": style.pct(lb["mean"], 1, sign=True),
        "kpi3_lbl": f"{leb_consistent.index[0].lower()} menjelang Lebaran: naik {int(lb.n_up)} dari {int(lb.n)} "
                    f"tahun, paling sedikit {style.pct(lb.worst, 1, sign=True)}",
        "kpi4_num": style.pct(market.max(), 0, sign=True),
        "kpi4_lbl": f"{market.idxmax().lower()} di pasar modern dibanding pasar tradisional",
    }


def build() -> str:
    data = load_data()
    summary = data["summary"].iloc[0]
    metrics = pd.read_csv(REPORTS_DIR / "forecast_metrics.csv", dtype={"horizon": str})
    interval = pd.read_csv(REPORTS_DIR / "forecast_next4w_interval.csv")
    latest = data["latest"]

    trend, groups = fig_trend(data["weekly"], data["events"], dict(zip(latest.commodity, latest.commodity_group)))
    events_fig, event_orders = fig_events(data["event_effect"])
    models_fig, model_orders = fig_models(metrics)
    up = latest.sort_values("change_30d").iloc[-1]

    options = []
    for group, commodities in groups:
        opts = "".join(
            f'<option value="{c}"{" selected" if c == DEFAULT_COMMODITY else ""}>{style.short_commodity(c)}</option>'
            for c in commodities)
        options.append(f'<optgroup label="{group}">{opts}</optgroup>')
    series_options = "".join(
        f'<option value="{_series_key(c)}">{style.short_commodity(c)} · {city.replace("Kota ", "")}</option>'
        for c, city, _ in SERIES)

    cabai = interval[interval.series.str.startswith(SERIES[0][0])].sort_values("step").iloc[-1]
    cabai_bt = metrics[(metrics.series.str.startswith(SERIES[0][0])) & (metrics.evaluation == "backtest")]
    naive_h = cabai_bt[cabai_bt.model == "naive"].set_index("horizon").mape

    values = {
        "plotly_version": get_plotlyjs_version(),
        "repo_url": REPO_URL, "dashboard_url": DASHBOARD_URL,
        "first_date": style.date_id(summary.first_date), "last_date": style.date_id(summary.last_date),
        "n_prices": f"{int(summary.n_prices):,}".replace(",", "."),
        "n_commodities": int(summary.n_commodities), "n_cities": int(summary.n_cities),
        **_kpis(data),
        "change_title": f"{up.short} naik paling tajam dalam 30 hari terakhir ({style.pct(up.change_30d, 1, sign=True)})",
        "fig_change": _div(fig_change(latest), "fig-change", "Perubahan harga 30 hari per komoditas"),
        "fig_volatility": _div(fig_volatility(data["volatility"]), "fig-volatility", "Koefisien variasi harga per komoditas"),
        "fig_season": _div(fig_season(data["season"]), "fig-season", "Peta panas pola musiman per bulan"),
        "trend_options": "".join(options),
        "fig_trend": _div(trend, "fig-trend", "Tren harga mingguan", {**CONFIG, "displayModeBar": "hover",
                                                                       "modeBarButtonsToRemove": ["lasso2d", "select2d"]}),
        "fig_events": _div(events_fig, "fig-events", "Perubahan harga menjelang Lebaran dan Natal"),
        "fig_city": _div(fig_city(data["city"]), "fig-city", "Peta panas harga relatif per kota"),
        "fig_market": _div(fig_market(data["market"]), "fig-market", "Selisih harga pasar modern dan tradisional"),
        "series_options": series_options,
        "fig_forecast": _div(fig_forecast(interval), "fig-forecast", "Prediksi harga 4 minggu ke depan"),
        "fig_models": _div(models_fig, "fig-models", "Akurasi model prediksi"),
        "cabai_point": style.rp(cabai.forecast),
        "cabai_lo": style.rp(cabai.lower_80, 100, "down"), "cabai_hi": style.rp(cabai.upper_80, 100, "up"),
        "naive_h1": style.pct(naive_h["1"]), "naive_h4": style.pct(naive_h["4"]),
        "orders_json": json.dumps({"fig-events": event_orders, "fig-models": model_orders}, ensure_ascii=False),
    }
    return Template(PAGE).substitute(values)


def main() -> None:
    SITE_DIR.mkdir(exist_ok=True)
    html = build()
    path = SITE_DIR / "index.html"
    path.write_text(html, encoding="utf-8")
    print(f"Tersimpan: {path} ({path.stat().st_size / 1024:.0f} KB)")


# ---------------------------------------------------------------------------
# Template HTML ($nama diganti oleh string.Template; CSS dan JS tidak memakai tanda dolar)
# ---------------------------------------------------------------------------
PAGE = """<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Harga Pangan Jabodetabek</title>
<meta name="description" content="Analisis interaktif harga harian 21 bahan pokok di 5 kota Jabodetabek, 2022–2026: risiko biaya, pola musiman, Lebaran, lokasi belanja, dan prediksi.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<script src="https://cdn.plot.ly/plotly-$plotly_version.min.js" charset="utf-8"></script>
<style>
:root {
  --bg: #fcfcfb; --card: #ffffff; --ink: #0b0b0b; --ink-2: #52514e; --line: #e4e3de;
  --blue: #2a78d6; --orange: #eb6834; --hero: #0e1621;
  color-scheme: light;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink);
       font: 16px/1.65 Inter, "Segoe UI", system-ui, -apple-system, Roboto, sans-serif; }
a { color: var(--blue); }
.wrap { max-width: 1080px; margin: 0 auto; padding: 0 20px; }
.hero { color: #f4f5f6; padding: 64px 0 48px;
        background: radial-gradient(900px 420px at 12% -10%, #24456d 0%, rgba(14,22,33,0) 70%),
                    radial-gradient(700px 380px at 100% 0%, #5a2e1c 0%, rgba(14,22,33,0) 65%), var(--hero); }
.eyebrow { font-size: 13px; letter-spacing: .09em; text-transform: uppercase; color: #9fb4ca; font-weight: 600; }
h1 { font-size: clamp(34px, 5.4vw, 56px); line-height: 1.06; margin: 14px 0 18px; letter-spacing: -.025em; font-weight: 700; }
.lead { font-size: 18.5px; color: #cbd5e1; max-width: 760px; margin: 0; }
.meta { font-size: 14px; color: #93a3b5; margin-top: 14px; }
.links { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 24px; }
.btn { display: inline-block; padding: 10px 16px; border-radius: 10px; font-weight: 600; font-size: 14.5px;
       text-decoration: none; border: 1px solid rgba(255,255,255,.18); color: #fff; background: rgba(255,255,255,.06); }
.btn.primary { background: var(--blue); border-color: var(--blue); }
.btn:hover { filter: brightness(1.12); }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 14px; margin-top: 40px; }
.kpi { background: rgba(255,255,255,.055); border: 1px solid rgba(255,255,255,.11); border-radius: 16px; padding: 18px 18px 16px; }
.kpi .num { font-size: 38px; font-weight: 700; letter-spacing: -.03em; line-height: 1.1; color: #fff; }
.kpi .lbl { font-size: 14px; color: #b6c2cf; line-height: 1.45; margin-top: 6px; }
nav.toc { position: sticky; top: 0; z-index: 5; background: rgba(252,252,251,.92); backdrop-filter: blur(8px);
          border-bottom: 1px solid var(--line); }
nav.toc .wrap { display: flex; gap: 18px; overflow-x: auto; white-space: nowrap; padding-top: 10px; padding-bottom: 10px; }
nav.toc a { color: var(--ink-2); text-decoration: none; font-size: 14px; font-weight: 500; }
nav.toc a:hover { color: var(--ink); }
section { padding: 56px 0 4px; scroll-margin-top: 48px; }
.num-tag { color: var(--blue); font-weight: 700; font-size: 13px; letter-spacing: .09em; }
h2 { font-size: clamp(23px, 3.1vw, 31px); line-height: 1.22; margin: 6px 0 10px; letter-spacing: -.015em; max-width: 860px; }
.intro { color: var(--ink-2); max-width: 780px; margin: 0 0 18px; }
.card { background: var(--card); border: 1px solid var(--line); border-radius: 18px; padding: 18px 18px 10px;
        box-shadow: 0 1px 2px rgba(16,24,40,.04), 0 12px 32px -18px rgba(16,24,40,.18); }
.card h3 { font-size: 16px; margin: 0 0 2px; }
.card .sub { font-size: 13.5px; color: var(--ink-2); margin: 0 0 8px; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
@media (max-width: 860px) { .grid2 { grid-template-columns: 1fr; } }
@media (max-width: 640px) { .card { padding: 12px 10px 6px; border-radius: 14px; } .hero { padding: 44px 0 36px; } }
.controls { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; margin: 0 0 10px; }
.controls label { font-size: 14px; color: var(--ink-2); font-weight: 500; }
select { font: inherit; font-size: 15px; padding: 8px 34px 8px 12px; border: 1px solid var(--line); border-radius: 10px;
         background: #fff url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8'%3E%3Cpath d='M1 1l5 5 5-5' stroke='%2352514e' stroke-width='1.6' fill='none'/%3E%3C/svg%3E") no-repeat right 12px center;
         appearance: none; color: var(--ink); min-width: 220px; }
.seg { display: inline-flex; border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }
.seg button { font: inherit; font-size: 14.5px; padding: 8px 14px; border: 0; background: #fff; color: var(--ink-2); cursor: pointer; }
.seg button[aria-pressed="true"] { background: var(--ink); color: #fff; }
.note { font-size: 13.5px; color: var(--ink-2); margin: 10px 2px 0; }
.callout { border-left: 3px solid var(--blue); background: #f3f7fc; padding: 12px 16px; border-radius: 0 12px 12px 0;
           color: var(--ink); margin: 18px 0 0; max-width: 860px; }
footer { margin-top: 64px; padding: 40px 0 56px; background: #f3f2ef; border-top: 1px solid var(--line);
         color: var(--ink-2); font-size: 14.5px; }
footer h3 { color: var(--ink); font-size: 16px; margin: 0 0 8px; }
footer ul { padding-left: 18px; margin: 0; }
.chart { width: 100%; }
</style>
</head>
<body>
<header class="hero">
  <div class="wrap">
    <div class="eyebrow">Proyek data · PIHPS Bank Indonesia</div>
    <h1>Harga Pangan Jabodetabek</h1>
    <p class="lead">Kapan harga bahan pokok naik, di mana belanja lebih murah, dan seberapa jauh harga bisa
      diprediksi: analisis untuk usaha kuliner dan katering.</p>
    <div class="meta">$n_prices harga harian · $n_commodities bahan pokok · $n_cities kota · $first_date – $last_date</div>
    <div class="links">
      <a class="btn primary" href="$dashboard_url" target="_blank" rel="noopener">Buka dashboard</a>
      <a class="btn" href="$repo_url" target="_blank" rel="noopener">Kode di GitHub</a>
    </div>
    <div class="kpis">
      <div class="kpi"><div class="num">$kpi1_num</div><div class="lbl">$kpi1_lbl</div></div>
      <div class="kpi"><div class="num">$kpi2_num</div><div class="lbl">$kpi2_lbl</div></div>
      <div class="kpi"><div class="num">$kpi3_num</div><div class="lbl">$kpi3_lbl</div></div>
      <div class="kpi"><div class="num">$kpi4_num</div><div class="lbl">$kpi4_lbl</div></div>
    </div>
  </div>
</header>

<nav class="toc" aria-label="Daftar isi"><div class="wrap">
  <a href="#terkini">Harga terkini</a><a href="#gejolak">Gejolak</a><a href="#musim">Musim</a>
  <a href="#tren">Tren</a><a href="#lebaran">Lebaran &amp; Natal</a><a href="#lokasi">Lokasi</a>
  <a href="#prediksi">Prediksi</a><a href="#metode">Metode</a>
</div></nav>

<main class="wrap">
  <section id="terkini">
    <div class="num-tag">01 · HARGA TERKINI</div>
    <h2>$change_title</h2>
    <p class="intro">Harga terakhir ($last_date) dibanding sekitar 30 hari sebelumnya, rata-rata 5 kota di pasar
      tradisional. Arahkan kursor (atau ketuk) batang untuk melihat harga per kg.</p>
    <div class="card">$fig_change</div>
  </section>

  <section id="gejolak">
    <div class="num-tag">02 · GEJOLAK HARGA</div>
    <h2>Cabai adalah risiko biaya terbesar</h2>
    <p class="intro">CV (koefisien variasi) = simpangan baku harga harian dibagi rata-ratanya dalam setahun: makin
      besar, makin sulit menyusun anggaran. Batang = rata-rata 2022–2026, titik = tiap tahun. Titik yang
      berdekatan berarti gejolaknya konsisten dari tahun ke tahun.</p>
    <div class="card">$fig_volatility</div>
  </section>

  <section id="musim">
    <div class="num-tag">03 · POLA MUSIMAN</div>
    <h2>Cabai dan bawang merah punya musim; bahan lain hampir tidak</h2>
    <p class="intro">Selisih harga tiap bulan dari tren 12 bulannya (moving average 2x12), rata-rata 2022–2026.
      Oranye = lebih mahal dari biasanya, biru = lebih murah. Baris paling atas = komoditas yang paling bermusim.</p>
    <div class="card">$fig_season</div>
  </section>

  <section id="tren">
    <div class="num-tag">04 · JELAJAHI</div>
    <h2>Tren harga mingguan per komoditas</h2>
    <p class="intro">Pilih komoditas. Geser slider di bawah grafik atau pakai tombol periode untuk memperbesar.
      Bidang krem = 28 hari menjelang Lebaran, abu-abu = menjelang Natal.</p>
    <div class="card">
      <div class="controls"><label for="trend-select">Komoditas</label>
        <select id="trend-select">$trend_options</select></div>
      $fig_trend
      <p class="note">Rata-rata mingguan 5 kota (rata-rata per kota dulu, lalu antarkota). Harga pasar modern jarang
        diperbarui, jadi garisnya bergerak seperti tangga.</p>
    </div>
  </section>

  <section id="lebaran">
    <div class="num-tag">05 · LEBARAN &amp; NATAL</div>
    <h2>Menjelang Lebaran, harga protein hewani naik sedikit tapi konsisten</h2>
    <p class="intro">Rata-rata harga 28 hari menjelang hari raya dibanding rata-rata 28 hari sebelumnya. Titik abu-abu
      = tiap tahun, berlian biru = rata-ratanya. Kenaikan kecil yang terjadi setiap tahun lebih berguna untuk
      perencanaan daripada lonjakan besar yang hanya sekali. Rata-rata bawang merah terlihat paling besar,
      tapi didominasi 2025 dan bertepatan dengan musim mahalnya (Maret–April); minyak kemasan terdongkrak
      pencabutan HET Maret 2022; cabai terlalu berisik untuk disimpulkan. Menjelang Natal, yang konsisten
      naik adalah telur; kenaikan cabai di sana bertepatan dengan fase naik musimannya (Oktober → Maret).</p>
    <div class="card">
      <div class="controls"><div class="seg" role="group" aria-label="Pilih hari raya">
        <button type="button" data-event="Menjelang Lebaran" aria-pressed="true">Lebaran</button>
        <button type="button" data-event="Menjelang Natal" aria-pressed="false">Natal</button>
      </div></div>
      $fig_events
    </div>
  </section>

  <section id="lokasi">
    <div class="num-tag">06 · TEMPAT BELANJA</div>
    <h2>Lokasi dan jenis pasar menentukan biaya</h2>
    <p class="intro">Kota dibandingkan di hari yang sama, supaya tren kenaikan harga tidak tercampur dengan beda
      antarkota. Pasar modern dibandingkan dengan pasar tradisional di kota dan tanggal yang sama.</p>
    <div class="grid2">
      <div class="card"><h3>Harga per kota</h3>
        <p class="sub">Median selisih dari rata-rata 5 kota di hari yang sama, pasar tradisional</p>$fig_city</div>
      <div class="card"><h3>Pasar modern vs tradisional</h3>
        <p class="sub">Median selisih harga di kota dan tanggal yang sama (minyak goreng curah tidak dijual di
          pasar modern)</p>$fig_market</div>
    </div>
  </section>

  <section id="prediksi">
    <div class="num-tag">07 · PREDIKSI</div>
    <h2>Tebakan terbaik untuk 1–4 minggu ke depan: harga minggu ini</h2>
    <p class="intro">Empat model dibandingkan: naive (harga minggu depan = minggu ini), seasonal naive (= 52 minggu
      lalu), ETS, dan ARIMA + Fourier. Dalam backtest 52 minggu, tidak ada model yang lebih akurat dari naive.
      Pita = rentang kesalahan nyata naive di backtest, jadi melebar seiring horizon.</p>
    <div class="card">
      <div class="controls"><label for="series-select">Deret</label>
        <select id="series-select">$series_options</select></div>
      $fig_forecast
    </div>
    <div class="card" style="margin-top:16px">
      <h3>Akurasi model (MAPE = rata-rata kesalahan dalam persen, makin kecil makin baik)</h3>
      <p class="sub">Batang = backtest 52 minggu · berlian = 8 minggu uji. Model dinilai dari backtest:
        satu jendela uji hanya satu sampel masa depan.</p>
      $fig_models
    </div>
    <p class="callout"><b>Untuk usaha katering:</b> pakai harga minggu ini sebagai titik tengah. Untuk cabai merah
      keriting, rata-rata kesalahannya $naive_h1 untuk 1 minggu dan $naive_h4 untuk 4 minggu; 8 dari 10
      kemungkinan harga 4 minggu lagi ada di $cabai_lo–$cabai_hi (sekarang $cabai_point). Seasonal naive menang
      di 8 minggu uji tapi paling buruk di backtest: satu jendela uji bisa menipu.</p>
  </section>
</main>

<footer id="metode">
  <div class="wrap grid2">
    <div>
      <h3>Metode</h3>
      <ul>
        <li>Data harga harian PIHPS Nasional (Bank Indonesia), diambil dengan script Python, dimuat ke star schema
          PostgreSQL (Neon), dianalisis dengan SQL.</li>
        <li>Satu data salah input dikeluarkan (tercatat di tabel <code>dq_exclusions</code>).</li>
        <li>Prediksi: data mingguan, evaluasi uji 8 minggu + backtest rolling-origin 52 titik × horizon 1–4 minggu.</li>
        <li>Halaman ini dibuat oleh <code>src/build_site.py</code> (Python + Plotly) dari database yang sama dengan
          dashboard.</li>
      </ul>
    </div>
    <div>
      <h3>Keterbatasan</h3>
      <ul>
        <li>Hanya 5 kota; DKI Jakarta diwakili Kota Jakarta Pusat.</li>
        <li>Harga rata-rata pasar sampel PIHPS, bukan harga grosir atau harga beli sebenarnya.</li>
        <li>Prediksi hanya memakai riwayat harga, tanpa cuaca, panen, atau distribusi.</li>
        <li>Data snapshot sampai $last_date. Kode, data, dan penjelasan lengkap:
          <a href="$repo_url">GitHub</a> · <a href="$dashboard_url">dashboard</a>.</li>
      </ul>
    </div>
  </div>
</footer>

<script>
var ORDERS = $orders_json;

// Tampilkan hanya trace dengan meta = key, lalu sesuaikan urutan kategori dan skala sumbu.
function showOnly(divId, key) {
  var gd = document.getElementById(divId);
  if (!gd || !gd.data) { return; }
  var visible = gd.data.map(function (t) { return t.meta === key; });
  Plotly.restyle(gd, { visible: visible });
  var update = { 'xaxis.autorange': true, 'yaxis.autorange': true };
  if (ORDERS[divId] && ORDERS[divId][key]) { update['yaxis.categoryarray'] = ORDERS[divId][key]; }
  Plotly.relayout(gd, update);
}

document.getElementById('trend-select').addEventListener('change', function (e) {
  showOnly('fig-trend', e.target.value);
});

document.getElementById('series-select').addEventListener('change', function (e) {
  showOnly('fig-forecast', e.target.value);
  showOnly('fig-models', e.target.value);
});

Array.prototype.forEach.call(document.querySelectorAll('.seg button'), function (btn) {
  btn.addEventListener('click', function () {
    Array.prototype.forEach.call(document.querySelectorAll('.seg button'), function (b) {
      b.setAttribute('aria-pressed', String(b === btn));
    });
    showOnly('fig-events', btn.getAttribute('data-event'));
  });
});

// Di layar sempit, angka di sel peta panas terlalu rapat dan colorbar memakan lebar: sembunyikan
// keduanya (angka tetap ada lewat hover, arti warna dijelaskan di teks pengantar).
if (window.matchMedia('(max-width: 640px)').matches) {
  ['fig-season', 'fig-city'].forEach(function (id) {
    var gd = document.getElementById(id);
    if (gd) { Plotly.restyle(gd, { texttemplate: '', showscale: false }); }
  });
}
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
