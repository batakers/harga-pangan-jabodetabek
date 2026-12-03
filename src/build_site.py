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
5 kota, pasar tradisional, kecuali disebut lain. Kartu temuan, CV, Lebaran/Natal (median), kota, dan
pasar dibaca dari view yang sama dengan dashboard, jadi angka web dan dashboard tidak bisa berbeda.
Gaya visual sama dengan grafik README dan dashboard (src/style.py): warna oranye/biru hanya untuk
perubahan minimal ±5%.

Susunan halaman ("cerita per bab", desain: docs/superpowers/specs/2026-12-04-redesign-halaman-web-design.md)
ada di src/site_template.html; script ini hanya menyiapkan data, grafik, dan angka untuk diisi ke sana.
- Judul bab dan "Catatan" di template ditulis tangan; _check_claims() memeriksa setiap klaimnya terhadap data
  dan menggagalkan build kalau ada yang tidak benar lagi setelah data diperbarui.
- Grafik disimpan sebagai JSON dan digambar setelah plotly.js (defer) dimuat: teks tampil lebih dulu, dan
  kalau plotly.js gagal dimuat, wadah grafik menampilkan pesan + tautan ke dashboard.

Jalankan dari root proyek, setelah load_db dan forecast:
    python -m src.build_site
"""
from __future__ import annotations

import json
import math
from html import escape
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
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
# Template HTML/CSS/JS halaman; $nama diisi oleh build() lewat string.Template.
TEMPLATE_PATH = Path(__file__).with_name("site_template.html")
REPO_URL = "https://github.com/batakers/harga-pangan-jabodetabek"
DASHBOARD_URL = "https://datastudio.google.com/reporting/4c19decc-894d-482c-9d4b-63d30e3733ec"
FONT = "Inter, 'Segoe UI', system-ui, -apple-system, Roboto, sans-serif"
BLUE, ORANGE = style.CATEGORICAL[0], style.CATEGORICAL[1]
NEUTRAL = "#efeeea"
# Divergen: dua warna + titik tengah abu-abu netral. Biru = lebih murah / di bawah normal,
# oranye = lebih mahal / di atas normal.
DIVERGING = [[0.0, BLUE], [0.5, NEUTRAL], [1.0, ORANGE]]
# Warna hanya untuk yang berarti (sama dengan dashboard): perubahan minimal ±5 poin persen berwarna
# oranye/biru, selebihnya abu-abu; batang CV disorot biru mulai 20%.
CHANGE_THRESHOLD = 5.0
CV_HIGHLIGHT = 20.0
MUTED = "#c9c8c3"
# Batang "menyala" untuk sorotan yang bukan arah harga (CV tinggi): abu-abu tua, supaya biru dan oranye
# di halaman ini hanya berarti turun/lebih murah dan naik/lebih mahal.
LIT = "#3d4b5c"
TOP_CHANGES = 8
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

# Kota dan jenis pasar: view yang sama dengan halaman 3 dashboard (sql/05_dashboard_views.sql,
# metode Q5 dan Q4), supaya angka di web dan dashboard tidak bisa berbeda.
Q_CITY = "SELECT commodity, city, median_rel_pct FROM v_city_gap"
Q_MARKET = "SELECT commodity, median_gap_pct, n_pairs FROM v_market_gap"

# Ringkasan yang juga dipakai kartu dashboard halaman 2: median Lebaran/Natal ("naik X dari N tahun")
# dan CV beserta peringkatnya. Dibaca dari view yang sama supaya kartu di web = kartu di dashboard.
Q_EVENT_SUMMARY = """
SELECT event_label, commodity, n_years, n_up, median_change_pct, min_change_pct, max_change_pct, summary_label
FROM v_event_summary
WHERE market_type = 'traditional'
"""
Q_CV_SUMMARY = """
SELECT commodity, avg_cv_pct, cv_rank, n_commodities, cv_rank_label, data_date_label
FROM v_commodity_summary
WHERE market_type = 'traditional'
"""


def load_data() -> dict[str, pd.DataFrame]:
    queries = {
        "summary": Q_SUMMARY, "latest": Q_LATEST, "volatility": Q_VOLATILITY, "season": Q_SEASON,
        "weekly": Q_WEEKLY, "events": Q_EVENTS, "event_effect": Q_EVENT_EFFECT, "city": Q_CITY,
        "market": Q_MARKET, "event_summary": Q_EVENT_SUMMARY, "cv_summary": Q_CV_SUMMARY,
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


def _pct0(value, sign: bool = False) -> str:
    """Persen tanpa desimal, dibulatkan setengah menjauhi nol seperti ROUND di PostgreSQL dan angka di
    dashboard: 2,5 -> '3%', −2,5 -> '−3%'. Pembulatan bawaan Python (round, format) memakai pembulatan
    bankir (2,5 -> 2), sehingga web dan dashboard bisa berbeda satu angka."""
    r = int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    text_ = f"{r:+d}" if sign else f"{r:d}"
    return text_.replace("-", "−") + "%"


def _change_color(value: float) -> str:
    """Oranye = naik/lebih mahal, biru = turun/lebih murah, abu-abu kalau perubahannya di bawah ±5%."""
    if value >= CHANGE_THRESHOLD:
        return ORANGE
    if value <= -CHANGE_THRESHOLD:
        return BLUE
    return MUTED


def fig_change(latest: pd.DataFrame) -> tuple[go.Figure, dict[str, list[str]], dict[str, int]]:
    """Awalnya hanya 8 perubahan terbesar (naik atau turun); tombol di halaman menampilkan semua komoditas.
    Kebanyakan komoditas bergerak di bawah ±1%, jadi 21 baris abu-abu hanya menenggelamkan jawabannya.
    Mengembalikan juga urutan kategori dan tinggi grafik untuk kedua tampilan ("top" dan "all")."""
    d = latest.sort_values("change_30d")
    top = d.loc[d.change_30d.abs().nlargest(TOP_CHANGES).index].sort_values("change_30d")
    fig = go.Figure()
    for key, rows in (("top", top), ("all", d)):
        fig.add_bar(
            x=rows.change_30d, y=rows.short, orientation="h", meta=key, visible=key == "top", showlegend=False,
            marker=dict(color=[_change_color(v) for v in rows.change_30d]),
            text=[style.pct(v, 1, sign=True) for v in rows.change_30d], textposition="outside", cliponaxis=False,
            textfont=dict(color=style.TEXT, size=12), customdata=rows.latest_price,
            hovertemplate="<b>%{y}</b><br>Harga terakhir: Rp%{customdata:,.0f}/kg"
                          "<br>Perubahan 30 hari: %{x:+.1f}%<extra></extra>",
        )
    heights = {"top": 26 * len(top) + 40, "all": 26 * len(d) + 40}
    _layout(fig, heights["top"], bargap=0.35, barcornerradius=4)
    fig.update_yaxes(categoryorder="array", categoryarray=list(top.short))
    fig.update_xaxes(ticksuffix="%", zeroline=True, zerolinecolor=style.TEXT_2, zerolinewidth=1,
                     range=_padded_range(d.change_30d))
    return fig, {"top": list(top.short), "all": list(d.short)}, heights


def fig_volatility(vol: pd.DataFrame, cv_summary: pd.DataFrame) -> go.Figure:
    """Batang = CV rata-rata dari v_commodity_summary (angka yang sama dengan kartu dan grafik CV di
    dashboard), titik = rata-rata 5 kota per tahun (v_volatility_yearly)."""
    avg = cv_summary.assign(cv_pct=cv_summary.avg_cv_pct.astype(float)).sort_values("cv_pct")
    row_max = vol.groupby("short").cv_pct.max().reindex(avg.short)
    fig = go.Figure()
    fig.add_bar(x=avg.cv_pct, y=avg.short, orientation="h", name="Rata-rata 2022–2026", showlegend=False,
                marker=dict(color=[LIT if v >= CV_HIGHLIGHT else MUTED for v in avg.cv_pct]),
                hovertemplate="<b>%{y}</b><br>Rata-rata CV 2022–2026: %{x:.1f}%<extra></extra>")
    # Legenda dari trace kosong: satu entri per warna batang (ikon legenda Plotly hanya satu warna).
    for name, color in ((f"CV ≥ {CV_HIGHLIGHT:.0f}%", LIT), (f"CV < {CV_HIGHLIGHT:.0f}%", MUTED)):
        fig.add_bar(x=[None], y=[None], orientation="h", name=name, marker=dict(color=color), hoverinfo="skip")
    fig.add_scatter(x=vol.cv_pct, y=vol.short, mode="markers", name="Per tahun",
                    marker=dict(color=style.TEXT, size=7, opacity=0.7, line=dict(color="#ffffff", width=1)),
                    customdata=vol.year,
                    hovertemplate="<b>%{y}</b> · %{customdata}<br>CV: %{x:.1f}%<extra></extra>")
    fig.add_trace(_end_labels(row_max.to_numpy(), avg.short, [_pct0(v) for v in avg.avg_cv_pct],
                              pad=0.03 * row_max.max()))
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


def fig_events(effect: pd.DataFrame, summary: pd.DataFrame) -> tuple[go.Figure, dict[str, list[str]]]:
    """Per acara: titik = tiap tahun, berlian = median (v_event_summary, sama dengan kartu dashboard).
    Median, bukan rata-rata: dengan 4-5 tahun data, satu tahun ekstrem (cabai rawit merah menjelang Natal
    2025: +82%) menyeret rata-rata jauh dari tahun-tahun lainnya. Acara dipilih lewat tombol."""
    fig = go.Figure()
    orders: dict[str, list[str]] = {}
    events = ["Menjelang Lebaran", "Menjelang Natal"]
    for event in events:
        d = effect[effect.event_label == event]
        stats = summary[summary.event_label == event].assign(
            median_change_pct=lambda d: d.median_change_pct.astype(float)).sort_values("median_change_pct")
        orders[event] = list(stats.short)
        visible = event == events[0]
        fig.add_scatter(x=d.change_pct, y=d.short, mode="markers", name="Tiap tahun", meta=event, visible=visible,
                        marker=dict(color=style.TEXT_2, size=7, opacity=0.5), customdata=d.year,
                        hovertemplate="<b>%{y}</b> · %{customdata}<br>%{x:+.1f}%<extra></extra>")
        # Legenda dari trace terpisah: Plotly mengambil warna titik pertama untuk ikon legenda, padahal
        # berlian di sini bisa oranye, biru, atau abu-abu. Ikon legenda dibuat abu-abu netral.
        fig.add_scatter(x=[None], y=[None], mode="markers", name="Median", meta=event, visible=visible,
                        marker=dict(symbol="diamond", size=12, color=style.TEXT_2), hoverinfo="skip")
        fig.add_scatter(x=stats.median_change_pct, y=stats.short, mode="markers", name="Median", meta=event,
                        visible=visible, showlegend=False,
                        marker=dict(symbol="diamond", size=12, line=dict(color="#ffffff", width=1.5),
                                    color=[_change_color(v) if abs(v) >= CHANGE_THRESHOLD else style.TEXT_2
                                           for v in stats.median_change_pct]),
                        customdata=stats.summary_label,
                        hovertemplate="<b>%{y}</b><br>Median: %{x:+.1f}%<br>%{customdata}<extra></extra>")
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
        marker=dict(color=[_change_color(v) for v in d.median_gap_pct]),
        text=[_pct0(v, sign=True) for v in d.median_gap_pct], textposition="outside", cliponaxis=False,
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
                    # Hanya naive yang berwarna: jawaban bab ini "naive paling akurat". Warna per model
                    # membuat mata mendarat di batang terpanjang, yaitu model terburuk.
                    name="Backtest 52 minggu", marker=dict(color=[BLUE if mo == "naive" else MUTED for mo in order]),
                    showlegend=False, hovertemplate="<b>%{y}</b><br>Backtest 52 minggu: %{x:.2f}%<extra></extra>")
        fig.add_scatter(x=[ho[mo] for mo in order], y=labels, mode="markers", meta=key, visible=visible,
                        name="Uji 8 minggu", marker=dict(symbol="diamond", size=12, color=style.TEXT,
                                                         line=dict(color="#ffffff", width=1.5)),
                        hovertemplate="<b>%{y}</b><br>Uji 8 minggu: %{x:.2f}%<extra></extra>")
        far = [max(bt[mo], ho[mo]) for mo in order]
        fig.add_trace(_end_labels(far, labels, [f"backtest {style.pct(bt[mo])}" for mo in order],
                                  pad=0.05 * max(far), meta=key, visible=visible))
    # Margin kanan lebar: label "backtest x%" di ujung batang terpanjang tidak boleh terpotong.
    _layout(fig, 270, bargap=0.38, barcornerradius=4, margin=dict(l=8, r=120, t=8, b=8))
    fig.update_yaxes(categoryorder="array", categoryarray=orders[_series_key(SERIES[0][0])])
    fig.update_xaxes(ticksuffix="%", rangemode="tozero")
    return fig, orders


# ---------------------------------------------------------------------------
# Halaman
# ---------------------------------------------------------------------------
def _div(fig: go.Figure, div_id: str, label: str, config: dict | None = None) -> str:
    """Wadah grafik. Data Plotly disimpan sebagai JSON dan baru digambar oleh skrip halaman setelah
    plotly.js (dimuat dengan defer) siap, jadi teks halaman tampil lebih dulu. Selama memuat, wadah
    menampilkan "Memuat grafik…" setinggi grafiknya (tidak ada lompatan tata letak); kalau plotly.js gagal
    dimuat, skrip halaman menggantinya dengan pesan gagal. `label` = temuan grafik untuk pembaca layar."""
    payload = json.loads(pio.to_json(fig, validate=False))
    payload["config"] = config or CONFIG
    # "</" di dalam <script> di-escape supaya teks seperti "</extra>" tidak pernah dibaca sebagai penutup tag.
    data_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", r"<\/")
    height = int(fig.layout.height or 450)
    return (f'<div class="chart" role="img" aria-label="{escape(label)}">'
            f'<div id="{div_id}" class="plot" style="min-height:{height}px">'
            f'<p class="chart-status">Memuat grafik…</p></div>'
            f'<script type="application/json" id="{div_id}-data">{data_json}</script></div>')


SEASONAL_TOP5 = {"Cabai rawit merah", "Cabai rawit hijau", "Cabai merah besar", "Cabai merah keriting", "Bawang merah"}
PROTEIN = ["Daging ayam ras", "Daging sapi 1", "Daging sapi 2", "Telur ayam ras"]


def _check_claims(data: dict[str, pd.DataFrame], metrics: pd.DataFrame) -> None:
    """Judul bab dan "Catatan" di src/site_template.html ditulis tangan, sedangkan angkanya diperbarui otomatis.
    Setiap klaim diperiksa di sini terhadap data; kalau ada yang tidak benar lagi setelah data diperbarui,
    build gagal dengan pesan jelas (perbarui teksnya), bukan diam-diam bertentangan dengan grafik."""
    failed: list[str] = []

    def claim(text_: str, ok) -> None:
        if not bool(ok):
            failed.append(text_)

    cv = data["cv_summary"].sort_values("cv_rank")
    claim("02 'Cabai adalah risiko biaya terbesar': 4 CV tertinggi semuanya cabai",
          cv.head(4).commodity.str.startswith("Cabai").all())

    amp = data["season"].groupby("short").seasonal_index.agg(lambda s: s.max() - s.min()).sort_values(ascending=False)
    claim("03 'Cabai dan bawang merah punya musim': 5 paling bermusim = 4 cabai + bawang merah",
          set(amp.index[:5]) == SEASONAL_TOP5)
    claim("03 'bahan lain hampir tidak': amplitudo musiman komoditas lain < 15 poin", amp.iloc[5:].max() < 15)

    es = data["event_summary"].set_index(["event_label", "short"])
    leb, natal = "Menjelang Lebaran", "Menjelang Natal"
    claim("05 'protein hewani naik sedikit tapi konsisten': daging/telur naik setiap tahun, median 0–5%",
          all(es.loc[(leb, s)].n_up == es.loc[(leb, s)].n_years
              and 0 < float(es.loc[(leb, s)].median_change_pct) < CHANGE_THRESHOLD for s in PROTEIN))
    bm = es.loc[(leb, "Bawang merah")]
    claim("05 Catatan 'bawang merah naik setiap tahun, rentangnya lebar' (≥ 20 poin)",
          bm.n_up == bm.n_years and float(bm.max_change_pct - bm.min_change_pct) >= 20)
    telur = es.loc[(natal, "Telur ayam ras")]
    claim("05 Catatan 'menjelang Natal, telur naik setiap tahun'", telur.n_up == telur.n_years)

    m = metrics[metrics.horizon == "all"]
    for commodity, city, _market in SERIES:
        name = f"{commodity}, {city.replace('Kota ', '')}"
        bt = m[(m.series == name) & (m.evaluation == "backtest")].set_index("model").mape.round(2)
        claim(f"07 'tidak ada model yang lebih akurat dari naive' ({name})", bt.drop("naive").min() >= bt["naive"])
    first = f"{SERIES[0][0]}, {SERIES[0][1].replace('Kota ', '')}"
    ho = m[(m.series == first) & (m.evaluation == "holdout_8w")].set_index("model").mape
    bt = m[(m.series == first) & (m.evaluation == "backtest")].set_index("model").mape
    claim(f"07 Catatan 'seasonal naive menang di uji 8 minggu, terburuk di backtest' ({first})",
          ho.idxmin() == "seasonal_naive" and bt.idxmax() == "seasonal_naive")

    if failed:
        raise ValueError("Klaim teks di src/site_template.html tidak sesuai data lagi; perbarui teksnya:\n- "
                         + "\n- ".join(failed))


def _kpis(data: dict[str, pd.DataFrame]) -> dict[str, str]:
    """Empat kartu temuan di header: angka besar + satu baris pembanding, dihitung dari data (bukan diketik)
    supaya tetap benar setelah data diperbarui. CV dan Lebaran dibaca dari view yang sama dengan kartu
    dashboard (v_commodity_summary, v_event_summary), jadi web dan dashboard tidak bisa berbeda."""
    cv = data["cv_summary"].sort_values("cv_rank").iloc[0]
    season = data["season"].assign(dev=lambda d: d.seasonal_index - 100).groupby(["short", "month"]).dev.mean()
    s_name, s_month = season.idxmax()
    # Lebaran: pilih kenaikan yang "pasti terjadi": paling sering naik, lalu kenaikan terkecilnya paling
    # besar, lalu median tertinggi. Bawang merah punya median lebih besar, tapi rentangnya +1% s.d. +56%
    # (didominasi 2025 dan musim mahalnya, lihat Q3 di sql/04_analysis.sql), jadi tidak berguna untuk anggaran.
    leb = data["event_summary"].query("event_label == 'Menjelang Lebaran'").assign(
        share=lambda d: d.n_up / d.n_years)
    lb = leb.sort_values(["share", "min_change_pct", "median_change_pct"], ascending=False).iloc[0]
    market = data["market"].set_index("short").median_gap_pct
    return {
        "data_date_label": cv.data_date_label,
        "kpi1_num": _pct0(cv.avg_cv_pct), "kpi1_title": "Variasi harga setahun (CV)",
        "kpi1_sub": f"{cv.short.lower()} · {cv.cv_rank_label}", "kpi1_href": "#gejolak",
        "kpi2_num": _pct0(season.max(), sign=True), "kpi2_title": "Bulan termahal",
        "kpi2_sub": f"{s_name.lower()} · {style.MONTHS_ID_FULL[s_month - 1]} vs tren 12 bulan", "kpi2_href": "#musim",
        "kpi3_num": _pct0(lb.median_change_pct, sign=True), "kpi3_title": "Menjelang Lebaran (median)",
        "kpi3_sub": f"{lb.short.lower()} · {lb.summary_label}", "kpi3_href": "#lebaran",
        "kpi4_num": _pct0(market.max(), sign=True), "kpi4_title": "Pasar modern vs tradisional",
        "kpi4_sub": f"{market.idxmax().lower()} · median, kota dan hari sama", "kpi4_href": "#lokasi",
    }


def build() -> str:
    data = load_data()
    summary = data["summary"].iloc[0]
    metrics = pd.read_csv(REPORTS_DIR / "forecast_metrics.csv", dtype={"horizon": str})
    interval = pd.read_csv(REPORTS_DIR / "forecast_next4w_interval.csv")
    latest = data["latest"]
    _check_claims(data, metrics)

    trend, groups = fig_trend(data["weekly"], data["events"], dict(zip(latest.commodity, latest.commodity_group)))
    events_fig, event_orders = fig_events(data["event_effect"], data["event_summary"])
    models_fig, model_orders = fig_models(metrics)
    change_fig, change_orders, change_heights = fig_change(latest)
    up = latest.sort_values("change_30d").iloc[-1]
    kpis = _kpis(data)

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
    # Titik awal prediksi = rata-rata minggu lengkap terakhir, yang bisa lebih awal dari tanggal data di
    # header ("Data per ..."). Tanggalnya ditulis supaya tidak ada dua "sekarang" yang berbeda.
    cabai_weekly = to_weekly(load_series(*SERIES[0]))

    # Label pembaca layar = temuan tiap grafik, bukan nama grafik.
    cv_top = data["cv_summary"].sort_values("cv_rank").iloc[0]
    city = data["city"].assign(city=data["city"].city.str.replace("Kota ", ""))
    city_max = city.loc[city.median_rel_pct.abs().idxmax()]
    market = data["market"].set_index("short").median_gap_pct
    labels = {
        "change": f"{up.short} naik paling tajam dalam 30 hari terakhir, {style.pct(up.change_30d, 1, sign=True)}",
        "volatility": f"CV tertinggi: {cv_top.short.lower()} {_pct0(cv_top.avg_cv_pct)}; "
                      f"4 tertinggi semuanya cabai",
        "season": f"Paling bermusim: cabai dan bawang merah; tertinggi {kpis['kpi2_sub']} {kpis['kpi2_num']}",
        "trend": "Tren harga mingguan pasar tradisional dan modern untuk komoditas yang dipilih",
        "events": f"Median perubahan menjelang Lebaran; naik setiap tahun: {kpis['kpi3_sub']}",
        "city": f"Selisih harga tiap kota dari rata-rata 5 kota; terbesar {city_max.short.lower()} di "
                f"{city_max.city} {_pct0(city_max.median_rel_pct, sign=True)}",
        "market": f"Pasar modern vs tradisional; terbesar {market.idxmax().lower()} {_pct0(market.max(), sign=True)}",
        "forecast": f"Prediksi naive 4 minggu {style.short_commodity(SERIES[0][0]).lower()}: 8 dari 10 kemungkinan "
                    f"{style.rp(cabai.lower_80, 100, 'down')}–{style.rp(cabai.upper_80, 100, 'up')}",
        "models": "Akurasi model di backtest 52 minggu: tidak ada model yang lebih akurat dari naive",
    }

    values = {
        "plotly_version": get_plotlyjs_version(),
        "repo_url": REPO_URL, "repo_blob": f"{REPO_URL}/blob/main", "dashboard_url": DASHBOARD_URL,
        "first_date": style.date_id(summary.first_date), "last_date": style.date_id(summary.last_date),
        "n_prices": f"{int(summary.n_prices):,}".replace(",", "."),
        "n_commodities": int(summary.n_commodities), "n_cities": int(summary.n_cities),
        "top_changes": TOP_CHANGES,
        **kpis,
        "change_title": f"{up.short} naik paling tajam dalam 30 hari terakhir ({style.pct(up.change_30d, 1, sign=True)})",
        "fig_change": _div(change_fig, "fig-change", labels["change"]),
        "fig_volatility": _div(fig_volatility(data["volatility"], data["cv_summary"]), "fig-volatility",
                               labels["volatility"]),
        "fig_season": _div(fig_season(data["season"]), "fig-season", labels["season"]),
        "trend_options": "".join(options),
        "fig_trend": _div(trend, "fig-trend", labels["trend"], {**CONFIG, "displayModeBar": "hover",
                                                                 "modeBarButtonsToRemove": ["lasso2d", "select2d"]}),
        "fig_events": _div(events_fig, "fig-events", labels["events"]),
        "fig_city": _div(fig_city(data["city"]), "fig-city", labels["city"]),
        "fig_market": _div(fig_market(data["market"]), "fig-market", labels["market"]),
        "series_options": series_options,
        "fig_forecast": _div(fig_forecast(interval), "fig-forecast", labels["forecast"]),
        "fig_models": _div(models_fig, "fig-models", labels["models"]),
        "cabai_point": style.rp(cabai_weekly.iloc[-1]), "cabai_last_date": style.date_id(cabai_weekly.index[-1]),
        "cabai_lo": style.rp(cabai.lower_80, 100, "down"), "cabai_hi": style.rp(cabai.upper_80, 100, "up"),
        "naive_h1": style.pct(naive_h["1"]), "naive_h4": style.pct(naive_h["4"]),
        "orders_json": json.dumps({"fig-events": event_orders, "fig-models": model_orders, "fig-change": change_orders},
                                  ensure_ascii=False),
        "heights_json": json.dumps({"fig-change": change_heights}),
    }
    return Template(TEMPLATE_PATH.read_text(encoding="utf-8")).substitute(values)


def main() -> None:
    SITE_DIR.mkdir(exist_ok=True)
    html = build()
    path = SITE_DIR / "index.html"
    path.write_text(html, encoding="utf-8")
    print(f"Tersimpan: {path} ({path.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
