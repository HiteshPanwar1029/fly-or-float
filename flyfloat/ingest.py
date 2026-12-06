# Downloads the monthly Census import files. Detail file is ~2 GB unzipped so it gets
# filtered while reading, then checked against the totals in IMP_COMM.TXT.
import argparse
import csv
import shutil
import tempfile
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb

from . import ROOT

URL = "https://www.census.gov/trade/downloads/20{yy}/Merch/im_m/IMDB{yy}{mm}.ZIP"
# default urllib user agent gets a 403
HEADERS = {"User-Agent": "fly-or-float/1.0 (+https://github.com/HiteshPanwar1029/fly-or-float)"}
MONTHLY = ROOT / "data" / "monthly"
OUT = ROOT / "data" / "peripherals_imports.parquet"
PARSE_SQL = (ROOT / "sql" / "01_parse_month.sql").read_text()

# column positions in IMP_COMM.TXT, 1-based
OFFICIAL = {"units": (193, 207), "value_usd": (223, 237), "air_kg": (283, 297), "air_charge_usd": (298, 312)}


def codes() -> tuple[bytes, ...]:
    with open(ROOT / "ref" / "products.csv", newline="") as f:
        return tuple(r["hs10"].encode() for r in csv.DictReader(f))


def months(start: str, end: str) -> list[str]:
    y, m = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    out = []
    while (y, m) <= (ey, em):
        out.append(f"{y % 100:02d}{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def member(z: zipfile.ZipFile, name: str) -> str:
    return next(n for n in z.namelist() if n.rsplit("/", 1)[-1].upper() == name)


def official_totals(z: zipfile.ZipFile, keep: tuple[bytes, ...]) -> dict:
    with z.open(member(z, "IMP_COMM.TXT")) as f:
        rows = [line.decode("latin-1") for line in f if line.startswith(keep)]
    return {r[:10]: {k: int(r[a - 1 : b]) for k, (a, b) in OFFICIAL.items()} for r in rows}


def reconcile(con, parquet: Path, official: dict) -> None:
    cols = ", ".join(f"sum({c})::BIGINT" for c in OFFICIAL)
    ours = {r[0]: dict(zip(OFFICIAL, r[1:])) for r in con.execute(f"SELECT hs10, {cols} FROM '{parquet}' GROUP BY 1").fetchall()}
    wrong = {h: (ours.get(h), o) for h, o in official.items() if ours.get(h) != o}
    if wrong or not official:
        raise ValueError(f"{parquet.stem}: totals differ from Census: {wrong or 'no official totals found'}")


def process(zip_path: Path, yymm: str) -> Path:
    keep = codes()
    target = MONTHLY / f"{yymm}.parquet"
    with zipfile.ZipFile(zip_path) as z, tempfile.TemporaryDirectory() as tmp:
        txt = Path(tmp) / "detail.txt"
        with z.open(member(z, "IMP_DETL.TXT")) as src, open(txt, "wb") as dst:
            dst.writelines(line for line in src if line.startswith(keep))
        part = Path(tmp) / f"{yymm}.parquet"
        with duckdb.connect() as con:
            con.execute(f"COPY ({PARSE_SQL.format(path=txt.as_posix())}) TO '{part.as_posix()}' (FORMAT parquet, COMPRESSION zstd)")
            reconcile(con, part, official_totals(z, keep))
        shutil.move(part, target)
    return target


def fetch(yymm: str) -> str:
    if (MONTHLY / f"{yymm}.parquet").exists():
        return f"{yymm} cached"
    for attempt in range(3):
        try:
            with tempfile.TemporaryDirectory() as tmp:
                z = Path(tmp) / "month.zip"
                req = urllib.request.Request(URL.format(yy=yymm[:2], mm=yymm[2:]), headers=HEADERS)
                with urllib.request.urlopen(req, timeout=120) as r, open(z, "wb") as f:
                    shutil.copyfileobj(r, f, 1 << 20)
                process(z, yymm)
            return f"{yymm} ok, totals match Census"
        except (OSError, zipfile.BadZipFile):
            if attempt == 2:
                raise
            time.sleep(10)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--start", default="2022-01")
    p.add_argument("--end", default="2026-09")
    a = p.parse_args()
    MONTHLY.mkdir(parents=True, exist_ok=True)
    wanted = months(a.start, a.end)
    with ThreadPoolExecutor(3) as pool:
        for msg in pool.map(fetch, wanted):
            print(msg, flush=True)
    files = [(MONTHLY / f"{m}.parquet").as_posix() for m in wanted]
    with duckdb.connect() as con:
        con.execute(f"COPY (SELECT * FROM read_parquet({files}) ORDER BY month, hs10, cty_code, district) TO '{OUT.as_posix()}' (FORMAT parquet, COMPRESSION zstd)")
        n, first, last = con.execute(f"SELECT count(*), min(month), max(month) FROM '{OUT.as_posix()}'").fetchone()
        print(f"{n:,} rows, {first:%b %Y} to {last:%b %Y}")


if __name__ == "__main__":
    main()
