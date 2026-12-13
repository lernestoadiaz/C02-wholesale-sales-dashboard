"""Stage the raw Iowa Liquor Sales zips as one Parquet file per year.

Raw zips in data/raw/ are never modified (ESP-DATOS-01). Each zip is extracted
to a temporary folder, read by DuckDB with every column as text (no type
coercion, so profiling sees the data exactly as published) and written to
data/processed/_staging/iowa_sales_raw_<year>.parquet. The temporary CSVs are
deleted afterwards.

Usage (from the case root):  python src/stage_raw.py [--force]
"""
from pathlib import Path
import re
import sys
import tempfile
import zipfile

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "2026-12_iowa-liquor-sales"
STAGING = ROOT / "data" / "processed" / "_staging"
ZIP_PATTERN = re.compile(r"iowa_liquor_sales_(\d{4})_\d+_rows\.zip$")


def stage_zip(con: duckdb.DuckDBPyConnection, zip_path: Path, year: str, force: bool) -> None:
    out = STAGING / f"iowa_sales_raw_{year}.parquet"
    if out.exists() and not force:
        print(f"[SKIP] {out.name} exists (use --force to rebuild)")
        return
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(zip_path) as zf:
        members = sorted(n for n in zf.namelist() if n.lower().endswith(".csv"))
        zf.extractall(tmp, members)
        glob = (Path(tmp) / "*.csv").as_posix()
        con.execute(
            f"""
            COPY (
                SELECT * EXCLUDE (filename), regexp_extract(filename, '[^/\\\\]+$') AS source_file
                FROM read_csv('{glob}', header = true, all_varchar = true,
                              filename = true, union_by_name = true)
            ) TO '{out.as_posix()}' (FORMAT parquet, COMPRESSION zstd)
            """
        )
    rows = con.execute(f"SELECT count(*) FROM '{out.as_posix()}'").fetchone()[0]
    print(f"[OK] {zip_path.name}: {len(members)} CSV -> {out.name} ({rows:,} rows)")


def main() -> int:
    force = "--force" in sys.argv
    zips = sorted(p for p in RAW_DIR.glob("*.zip") if ZIP_PATTERN.search(p.name))
    if not zips:
        print(f"[FAIL] no zips found in {RAW_DIR.relative_to(ROOT)}")
        return 1
    STAGING.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET preserve_insertion_order = false")
    for z in zips:
        stage_zip(con, z, ZIP_PATTERN.search(z.name).group(1), force)
    return 0


if __name__ == "__main__":
    sys.exit(main())
