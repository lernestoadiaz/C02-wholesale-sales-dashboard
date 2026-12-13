"""Environment check for C02.

Verifies Python and package versions and, if raw files are present, that
DuckDB can read them. Read-only: it never writes to data/raw/.

Usage (from the case root):  python src/check_env.py
"""
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PACKAGES = ["duckdb", "pandas", "pyarrow", "matplotlib", "notebook", "ipykernel"]


def check_python() -> bool:
    ok = sys.version_info >= (3, 12)
    print(f"[{'OK' if ok else 'FAIL'}] Python {sys.version.split()[0]} (needs >= 3.12)")
    return ok


def check_packages() -> bool:
    ok = True
    for pkg in PACKAGES:
        try:
            print(f"[OK] {pkg} {version(pkg)}")
        except PackageNotFoundError:
            print(f"[FAIL] {pkg} not installed")
            ok = False
    return ok


def check_raw_files() -> bool:
    """Optional until C02-T04: reports raw CSVs if they exist."""
    files = sorted(RAW.rglob("*.csv"))
    if not files:
        print("[INFO] no raw CSV yet in data/raw/ (expected until C02-T04)")
        return True
    import duckdb

    con = duckdb.connect()
    for f in files:
        rows = con.execute(f"SELECT count(*) FROM read_csv('{f.as_posix()}')").fetchone()[0]
        print(f"[OK] {f.relative_to(ROOT).as_posix()}: {rows:,} rows")
    return True


if __name__ == "__main__":
    results = [check_python(), check_packages()]
    if results[-1]:
        results.append(check_raw_files())
    print("\nEnvironment ready." if all(results) else "\nFix the items marked FAIL.")
    sys.exit(0 if all(results) else 1)
