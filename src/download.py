"""Unduh data harian PIHPS (Bank Indonesia) ke data/raw/ lewat endpoint JSON.

Endpoint ini adalah sumber data tabel di halaman "Tabel Harga Berdasarkan Daerah". Saat kita klik
"Lihat Laporan" di browser, halaman memanggil URL yang sama persis. Endpoint ini tidak
didokumentasikan resmi dan bisa berubah. Kalau berubah, kembali ke unduh manual
(lihat docs/SUMBER-DATA.md).

Aturan yang dipakai script ini:
- Satu request = satu kota x satu jenis pasar x satu tahun. Rentang 5 tahun sekaligus terlalu berat
  untuk server (lihat tabel batas rentang di docs/SUMBER-DATA.md).
- Ada jeda DELAY_SECONDS antar-request, supaya beban ke server tidak lebih berat dari orang
  yang mengunduh lewat browser.
- Respons disimpan apa adanya (byte yang sama persis dengan yang dikirim server). Pembersihan
  dilakukan di src/ingest.py, bukan di sini.
- File yang sudah ada dilewati, jadi script aman dijalankan ulang kalau terputus di tengah jalan.
  Tahun berjalan hanya diunduh ulang (sampai tanggal terbaru) kalau diminta dengan --refresh.

Jalankan dari root proyek:
    python -m src.download                 # semua kota, jenis pasar, dan tahun
    python -m src.download --dry-run       # tampilkan daftar file tanpa mengunduh
    python -m src.download --refresh       # perbarui file tahun berjalan ke tanggal terbaru
    python -m src.download --city kota-bogor --market-type modern --year 2023
"""
from __future__ import annotations

import argparse
import http.client
import json
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from src.config import DATA_RAW
from src.ingest import CITIES

BASE_URL = "https://www.bi.go.id/hargapangan/WebSite/TabelHarga/GetGridDataDaerah"

# ID dari endpoint referensi PIHPS: GetRefPriceType, GetRefProvince, GetRefRegency (dicek 2 Des 2026).
PRICE_TYPE_IDS = {"traditional": 1, "modern": 2}
REGION_IDS = {  # kunci sama dengan CITIES di src/ingest.py: (province_id, regency_id)
    "kota-jakarta-pusat": (13, 34),
    "kota-bogor": (12, 31),
    "kota-depok": (12, 32),
    "kota-bekasi": (12, 30),
    "kota-tangerang": (11, 26),
}
FIRST_YEAR = 2022

DELAY_SECONDS = 10       # jeda antar-request
TIMEOUT_SECONDS = 600    # data setahun bisa butuh waktu lama di sisi server
RETRY_WAIT_SECONDS = 60  # kalau gagal, tunggu sekali lalu coba lagi
USER_AGENT = "Mozilla/5.0 (compatible; data-download-script)"

ARCHIVE_DIR = DATA_RAW / "arsip"

assert set(REGION_IDS) == set(CITIES), "REGION_IDS dan CITIES di src/ingest.py harus berisi kota yang sama"


def year_periods(today: date) -> list[tuple[date, date]]:
    """Periode per tahun dari FIRST_YEAR. Tahun berjalan berhenti di hari kemarin
    (data hari ini mungkin belum lengkap)."""
    last_day = today - timedelta(days=1)
    return [
        (date(year, 1, 1), min(date(year, 12, 31), last_day))
        for year in range(FIRST_YEAR, last_day.year + 1)
    ]


def file_prefix(market_type: str, city: str, start: date) -> str:
    return f"pihps_{market_type}_{city}_{start:%Y-%m-%d}_"


def file_name(market_type: str, city: str, start: date, end: date) -> str:
    """Nama file sesuai aturan di data/raw/CATATAN_UNDUHAN.md."""
    return f"{file_prefix(market_type, city, start)}{end:%Y-%m-%d}.json"


def existing_files(market_type: str, city: str, start: date) -> list[Path]:
    """File di data/raw/ untuk kota, jenis pasar, dan tahun yang sama (tanggal selesai apa pun)."""
    return sorted(DATA_RAW.glob(f"{file_prefix(market_type, city, start)}*.json"))


def build_url(market_type: str, city: str, start: date, end: date) -> str:
    province_id, regency_id = REGION_IDS[city]
    params = {
        "price_type_id": PRICE_TYPE_IDS[market_type],
        "comcat_id": "",       # kosong = semua komoditas
        "province_id": province_id,
        "regency_id": regency_id,
        "market_id": "",       # kosong = rata-rata semua pasar di kota itu
        "tipe_laporan": 1,     # 1 = harian
        "start_date": f"{start:%Y-%m-%d}",
        "end_date": f"{end:%Y-%m-%d}",
    }
    return f"{BASE_URL}?{urllib.parse.urlencode(params)}"


def fetch(url: str) -> bytes:
    """Ambil respons dan pastikan isinya JSON PIHPS yang berisi baris data."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        body = response.read()

    payload = json.loads(body)  # gagal di sini kalau server mengirim HTML (mis. halaman error)
    if not isinstance(payload, dict) or not payload.get("data"):
        raise ValueError("respons tidak berisi baris data")
    return body


def archive_files(files: list[Path]) -> None:
    """Pindahkan file lama ke data/raw/arsip/ (tidak dihapus). src/ingest.py hanya membaca level
    atas data/raw/, jadi tanggal yang sama tidak terbaca dua kali."""
    for old in files:
        ARCHIVE_DIR.mkdir(exist_ok=True)
        old.rename(ARCHIVE_DIR / old.name)
        print(f"  file lama dipindah ke arsip/: {old.name}")


def download_one(url: str, target: Path) -> None:
    for attempt in (1, 2):
        try:
            started = time.monotonic()
            body = fetch(url)
            break
        # OSError mencakup URLError, timeout, dan koneksi putus. HTTPException mencakup
        # IncompleteRead (koneksi terputus di tengah respons). ValueError = bukan JSON / data kosong.
        except (OSError, http.client.HTTPException, ValueError) as error:
            if attempt == 2:
                raise
            print(f"  gagal ({error}); coba lagi dalam {RETRY_WAIT_SECONDS} detik")
            time.sleep(RETRY_WAIT_SECONDS)

    # Tulis ke file sementara dulu, baru ganti nama. Kalau script terhenti di tengah, tidak ada
    # file setengah jadi yang nanti dianggap "sudah diunduh".
    partial = target.with_suffix(".part")
    partial.write_bytes(body)
    partial.replace(target)
    print(f"  tersimpan: {len(body):,} byte, {time.monotonic() - started:.0f} detik")


def needs_download(job: tuple, refresh: bool) -> bool:
    market_type, city, start, end = job
    existing = existing_files(market_type, city, start)
    if not existing:
        return True
    # Sudah ada file untuk tahun ini. Unduh ulang hanya kalau diminta (--refresh) dan file yang
    # ada belum sampai tanggal terbaru (berlaku untuk tahun berjalan).
    return refresh and existing[-1].name != file_name(*job)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--city", choices=sorted(REGION_IDS))
    parser.add_argument("--market-type", choices=sorted(PRICE_TYPE_IDS))
    parser.add_argument("--year", type=int)
    parser.add_argument("--refresh", action="store_true", help="perbarui file tahun berjalan ke tanggal terbaru")
    parser.add_argument("--dry-run", action="store_true", help="tampilkan daftar file tanpa mengunduh")
    args = parser.parse_args()

    jobs = [
        (market_type, city, start, end)
        for market_type in PRICE_TYPE_IDS
        for city in REGION_IDS
        for start, end in year_periods(date.today())
        if (args.city in (None, city))
        and (args.market_type in (None, market_type))
        and (args.year in (None, start.year))
    ]
    todo = [job for job in jobs if needs_download(job, args.refresh)]
    print(f"{len(jobs)} file sesuai filter, {len(jobs) - len(todo)} sudah ada, {len(todo)} akan diunduh")

    failed = []
    for i, job in enumerate(todo, start=1):
        target = DATA_RAW / file_name(*job)
        print(f"[{i}/{len(todo)}] {target.name}")
        if args.dry_run:
            continue
        if i > 1:
            time.sleep(DELAY_SECONDS)
        try:
            old_files = [p for p in existing_files(*job[:3]) if p != target]
            download_one(build_url(*job), target)
            archive_files(old_files)  # baru dipindah setelah file baru berhasil tersimpan
        except Exception as error:  # catat lalu lanjut ke file berikutnya
            print(f"  GAGAL: {error}")
            failed.append(target.name)

    if failed:
        raise SystemExit(f"{len(failed)} file gagal diunduh. Jalankan ulang script untuk mencoba lagi:\n- "
                         + "\n- ".join(failed))
    if not args.dry_run:
        print("Selesai. Catat unduhan di data/raw/CATATAN_UNDUHAN.md, lalu jalankan: python -m src.ingest")


if __name__ == "__main__":
    main()
