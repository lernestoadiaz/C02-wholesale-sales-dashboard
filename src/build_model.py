"""Build the C02 star schema and Looker Studio extracts (one command).

Implements the preparation rules R01-R14 of reports/data_model.md:

    raw zips -> _staging (R01, src/stage_raw.py) -> deduplicated, typed lines
    -> fact_sales + 5 dimensions + dim_date  (data/processed/model/*.parquet)
    -> aggregated CSVs for Looker Studio     (data/processed/looker/*.csv)
    -> small sample of the model for GitHub  (data/sample/*.csv)

Every check that guards a rule stops the run with [FAIL] and exit code 1.
Raw data is never modified (ESP-DATOS-01); all outputs are rebuilt on each run.

Usage (from the case root):
    python src/build_model.py             # stages missing years, then builds
    python src/build_model.py --restage   # re-stages every year from the zips
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import duckdb
import pandas as pd

import stage_raw  # same folder (src/); R01

ROOT = Path(__file__).resolve().parents[1]
STAGING = ROOT / "data" / "processed" / "_staging"
MODEL_DIR = ROOT / "data" / "processed" / "model"
LOOKER_DIR = ROOT / "data" / "processed" / "looker"
SAMPLE_DIR = ROOT / "data" / "sample"
REFERENCE = ROOT / "src" / "reference"
TMP_DIR = ROOT / ".tmp"  # DuckDB spill files (git-ignored)

DATE_MIN, DATE_MAX = "2023-01-01", "2025-12-31"  # scope (D-C02-06)
LIFECYCLE_YEARS = (2024, 2025)  # New/Lost need a prior year in scope (data_model.md §3)
SAMPLE_MONTH = "2025-12"  # one full month: invoice-level IDs, dedup period, returns
LOOKER_MAX_BYTES = 100 * 1024 * 1024  # Looker Studio CSV upload limit (D-C02-05)
SNAKE_CASE = re.compile(r"^[a-z][a-z0-9_]*$")
UNKNOWN = "Unknown"
INDEPENDENT = "Independent"


class PipelineError(Exception):
    """A rule check failed; the run stops."""


def check(condition: bool, message: str) -> None:
    if not condition:
        raise PipelineError(message)


def sql_path(path: Path) -> str:
    return path.as_posix().replace("'", "''")


def scalar(con: duckdb.DuckDBPyConnection, sql: str):
    return con.execute(sql).fetchone()[0]


# ---------------------------------------------------------------- R01 staging
def ensure_staging(con: duckdb.DuckDBPyConnection, restage: bool) -> list[Path]:
    zips = sorted(p for p in stage_raw.RAW_DIR.glob("*.zip") if stage_raw.ZIP_PATTERN.search(p.name))
    if zips:
        STAGING.mkdir(parents=True, exist_ok=True)
        for z in zips:
            stage_raw.stage_zip(con, z, stage_raw.ZIP_PATTERN.search(z.name).group(1), restage)
    else:
        check(not restage, "--restage needs the raw zips in data/raw/2026-12_iowa-liquor-sales/")
        print("[INFO] no raw zips found; using the existing staging files")
    files = sorted(STAGING.glob("iowa_sales_raw_*.parquet"))
    check(bool(files), "no staging files in data/processed/_staging/ and no raw zips to build them")
    return files


# ------------------------------------------------------- R02-R03 clean lines
def load_lines(con: duckdb.DuckDBPyConnection, files: list[Path]) -> dict:
    glob = ", ".join(f"'{sql_path(f)}'" for f in files)
    con.execute(f"CREATE TABLE src AS SELECT * EXCLUDE (source_file) FROM read_parquet([{glob}])")
    cols = [r[0] for r in con.execute("DESCRIBE src").fetchall()]
    published_rows = scalar(con, "SELECT count(*) FROM src")

    # R02: exact duplicates over all published columns (source_file excluded: the
    # duplicate copies come from different part files, F3).
    con.execute("CREATE TABLE clean AS SELECT DISTINCT * FROM src")

    # Published totals per month, for the Data Quality table (Q01-Q02).
    con.execute(
        """
        CREATE TABLE dq_published AS
        SELECT strftime(CAST(ordered_on AS DATE), '%Y-%m') AS year_month,
               count(*) AS published_rows,
               sum(CAST(sales_dollars AS DECIMAL(18, 2))) AS published_sales_usd
        FROM src GROUP BY 1
        """
    )
    con.execute("DROP TABLE src")

    # R03: guards against silent rounding (DuckDB casts '12.5' to INTEGER 13), then strict
    # casts (CAST, not TRY_CAST: any value that cannot be converted stops the run).
    for col in ("sales_bottles", "pack", "bottle_volume_ml"):
        bad = scalar(con, f"SELECT count(*) FROM clean WHERE NOT regexp_full_match(trim({col}), '-?[0-9]+')")
        check(bad == 0, f"R03: {bad:,} values of {col} are not whole numbers")
    for col in ("sales_dollars",):
        bad = scalar(con, f"SELECT count(*) FROM clean WHERE CAST({col} AS DECIMAL(18, 6)) <> CAST({col} AS DECIMAL(18, 2))")
        check(bad == 0, f"R03: {bad:,} values of {col} have more than 2 decimals")

    # R04: deterministic surrogate key; rows are distinct, so ordering by every column is a total order.
    lead = ["ordered_on", "invoice_id", "store_no", "item_no"]
    order_by = ", ".join(lead + [c for c in cols if c not in lead])
    try:
        con.execute(
            f"""
            CREATE TABLE lines AS
            SELECT row_number() OVER (ORDER BY {order_by}) AS sales_line_id,
                   CAST(ordered_on AS DATE) AS sale_date,
                   invoice_id,
                   CASE WHEN regexp_full_match(invoice_id, 'R?INV-[0-9]{{11}}') THEN 'line-level'
                        WHEN regexp_full_match(invoice_id, 'R?INV-[0-9]{{6}}') THEN 'invoice-level'
                   END AS invoice_id_era,                                   -- R05
                   store_no,                                                -- R09: text, as published
                   norm(store_name) AS store_name,
                   norm(store_address) AS address,
                   norm(store_city) AS city,
                   trim(store_zip_code) AS zip_code,
                   trim(county_fips_code) AS county_fips,
                   norm(county_name) AS county,
                   category_code, norm(category_name) AS category_name,
                   vendor_number, norm(vendor_name) AS vendor_name,
                   item_no, norm(im_desc) AS item_description,
                   CAST(pack AS INTEGER) AS pack,
                   CAST(bottle_volume_ml AS INTEGER) AS bottle_volume_ml,
                   CAST(sales_bottles AS INTEGER) AS bottles,
                   CAST(sales_dollars AS DECIMAL(14, 2)) AS sales_usd,      -- R08
                   CAST(CAST(sales_bottles AS BIGINT) * CAST(bottle_volume_ml AS BIGINT) / 1000.0
                        AS DECIMAL(14, 3)) AS liters,                       -- R06
                   CAST(sales_liters AS DOUBLE) AS published_liters,
                   CAST(sales_bottles AS INTEGER) < 0 AS is_return          -- R07
            FROM clean
            """
        )
    except duckdb.ConversionException as exc:
        raise PipelineError(f"R03: a cast failed -> {exc}") from exc
    con.execute("DROP TABLE clean")

    dedup_rows = scalar(con, "SELECT count(*) FROM lines")
    out_of_scope = scalar(con, f"SELECT count(*) FROM lines WHERE sale_date NOT BETWEEN DATE '{DATE_MIN}' AND DATE '{DATE_MAX}'")
    con.execute(f"DELETE FROM lines WHERE sale_date NOT BETWEEN DATE '{DATE_MIN}' AND DATE '{DATE_MAX}'")

    unclassified = scalar(con, "SELECT count(*) FROM lines WHERE invoice_id_era IS NULL")
    check(unclassified == 0, f"R05: {unclassified:,} invoice IDs match neither the line-level nor the invoice-level format")
    for key in ("store_no", "item_no", "vendor_number", "category_code"):
        nulls = scalar(con, f"SELECT count(*) FROM lines WHERE {key} IS NULL")
        check(nulls == 0, f"{key}: {nulls:,} empty keys")
    print(f"[OK] R02-R05: {published_rows:,} published rows -> {dedup_rows:,} after removing "
          f"{published_rows - dedup_rows:,} exact duplicates; {out_of_scope:,} outside {DATE_MIN}..{DATE_MAX}")
    return {"published_rows": published_rows, "dedup_rows": dedup_rows, "out_of_scope_rows": out_of_scope}


# ---------------------------------------------------------------- dimensions
def latest(key: str, cols: str, where: str = "TRUE") -> str:
    """SQL for the values on the latest line of each key (R10); ties broken by the highest line id."""
    return f"""
        SELECT {key}, {cols} FROM (
            SELECT *, row_number() OVER (PARTITION BY {key} ORDER BY sale_date DESC, sales_line_id DESC) AS rn
            FROM lines WHERE {where}) WHERE rn = 1
    """


def apply_chain_rules(names: pd.Series) -> pd.Series:
    """R12: ordered regex rules on the current store name; first match wins."""
    rules = pd.read_csv(REFERENCE / "chain_rules.csv", dtype={"pattern": str, "chain": str}).sort_values("priority")
    check(rules["priority"].is_unique, "chain_rules.csv: duplicate priorities")
    compiled = [(re.compile(p), c) for p, c in zip(rules["pattern"], rules["chain"])]

    def match(name: str) -> str:
        for pattern, chain in compiled:
            if pattern.search(name):
                return chain
        return INDEPENDENT

    return names.map(match)


def apply_families(codes: pd.Series) -> pd.Series:
    """R13: family by the longest matching category-code prefix."""
    ref = pd.read_csv(REFERENCE / "category_families.csv", dtype=str)
    check(ref["code_prefix"].is_unique, "category_families.csv: duplicate prefixes")
    prefixes = sorted(zip(ref["code_prefix"], ref["family"]), key=lambda t: len(t[0]), reverse=True)

    def match(code: str):
        return next((fam for pre, fam in prefixes if code.startswith(pre)), None)

    families = codes.map(match)
    missing = sorted(codes[families.isna()])
    check(not missing, f"R13: category codes without a family: {missing}")
    return families


def build_dimensions(con: duckdb.DuckDBPyConnection) -> dict:
    # dim_store: name from the latest line; location from the latest line that has one (R10-R11).
    stores = con.execute(
        f"""
        WITH name AS ({latest('store_no', 'store_name')}),
             loc AS ({latest('store_no', 'address, city, zip_code, county_fips, county', 'county_fips IS NOT NULL')}),
             span AS (SELECT store_no, min(sale_date) AS first_purchase_date, max(sale_date) AS last_purchase_date
                      FROM lines GROUP BY 1)
        SELECT row_number() OVER (ORDER BY n.store_no) AS store_key, n.store_no, n.store_name,
               coalesce(l.address, '{UNKNOWN}') AS address, coalesce(l.city, '{UNKNOWN}') AS city,
               coalesce(l.zip_code, '{UNKNOWN}') AS zip_code, coalesce(l.county_fips, '{UNKNOWN}') AS county_fips,
               coalesce(l.county, '{UNKNOWN}') AS county, s.first_purchase_date, s.last_purchase_date
        FROM name n LEFT JOIN loc l USING (store_no) JOIN span s USING (store_no)
        """
    ).df()
    stores.insert(3, "chain", apply_chain_rules(stores["store_name"]))
    stores.insert(4, "is_chain", stores["chain"] != INDEPENDENT)
    con.register("stores_df", stores)
    con.execute(
        "CREATE TABLE dim_store AS SELECT * REPLACE (CAST(first_purchase_date AS DATE) AS first_purchase_date, "
        "CAST(last_purchase_date AS DATE) AS last_purchase_date) FROM stores_df"
    )
    con.unregister("stores_df")

    con.execute(
        f"""
        CREATE TABLE dim_item AS
        SELECT row_number() OVER (ORDER BY item_no) AS item_key, item_no, item_description, pack, bottle_volume_ml
        FROM ({latest('item_no', 'item_description, pack, bottle_volume_ml')})
        """
    )
    con.execute(
        f"""
        CREATE TABLE dim_vendor AS
        SELECT row_number() OVER (ORDER BY vendor_number) AS vendor_key, vendor_number, vendor_name
        FROM ({latest('vendor_number', 'vendor_name')})
        """
    )
    cats = con.execute(
        f"""
        SELECT row_number() OVER (ORDER BY category_code) AS category_key, category_code, category_name
        FROM ({latest('category_code', 'category_name')})
        """
    ).df()
    cats["family"] = apply_families(cats["category_code"])
    con.register("cats_df", cats)
    con.execute("CREATE TABLE dim_category AS SELECT * FROM cats_df")
    con.unregister("cats_df")

    con.execute(
        f"""
        CREATE TABLE dim_date AS
        SELECT CAST(strftime(d, '%Y%m%d') AS INTEGER) AS date_key, CAST(d AS DATE) AS date,
               year(d) AS year, quarter(d) AS quarter, month(d) AS month,
               strftime(d, '%B') AS month_name, strftime(d, '%Y-%m') AS year_month,
               CAST(date_trunc('month', d) AS DATE) AS month_start,
               isodow(d) AS day_of_week, strftime(d, '%A') AS day_name, isodow(d) >= 6 AS is_weekend
        FROM range(DATE '{DATE_MIN}', DATE '{DATE_MAX}' + INTERVAL 1 DAY, INTERVAL 1 DAY) t(d)
        """
    )
    families = cats["family"].nunique()
    print(f"[OK] R10-R13: {len(stores):,} stores, {scalar(con, 'SELECT count(*) FROM dim_item'):,} items, "
          f"{scalar(con, 'SELECT count(*) FROM dim_vendor'):,} vendors, {len(cats)} categories -> {families} families")
    return {"families": families}


# ---------------------------------------------------------------------- fact
def build_fact(con: duckdb.DuckDBPyConnection) -> dict:
    con.execute(
        """
        CREATE TABLE fact_sales AS
        SELECT l.sales_line_id, CAST(strftime(l.sale_date, '%Y%m%d') AS INTEGER) AS date_key,
               s.store_key, i.item_key, v.vendor_key, c.category_key,   -- vendor/category as sold (D-C02-08)
               l.invoice_id, l.invoice_id_era, l.bottles, l.sales_usd, l.liters, l.is_return
        FROM lines l
        JOIN dim_store s USING (store_no)
        JOIN dim_item i USING (item_no)
        JOIN dim_vendor v USING (vendor_number)
        JOIN dim_category c USING (category_code)
        """
    )
    n_lines, n_fact = scalar(con, "SELECT count(*) FROM lines"), scalar(con, "SELECT count(*) FROM fact_sales")
    check(n_fact == n_lines, f"fact_sales has {n_fact:,} rows, expected {n_lines:,} (a dimension join lost rows)")
    check(scalar(con, "SELECT count(DISTINCT sales_line_id) FROM fact_sales") == n_fact, "R04: sales_line_id is not unique")
    orphans = scalar(con, "SELECT count(*) FROM fact_sales f ANTI JOIN dim_date d USING (date_key)")
    check(orphans == 0, f"{orphans:,} fact rows without a date in dim_date")
    for table, key in (("dim_store", "store_key"), ("dim_item", "item_key"), ("dim_vendor", "vendor_key"),
                       ("dim_category", "category_key"), ("dim_date", "date_key")):
        dup = scalar(con, f"SELECT count(*) - count(DISTINCT {key}) FROM {table}")
        check(dup == 0, f"{table}.{key} is not unique")

    totals = con.execute(
        """
        SELECT count(*), sum(sales_usd), sum(bottles), sum(liters),
               sum(sales_usd) FILTER (WHERE bottles > 0), -sum(sales_usd) FILTER (WHERE bottles < 0),
               count(*) FILTER (WHERE is_return)
        FROM fact_sales
        """
    ).fetchone()
    src = con.execute("SELECT sum(sales_usd), sum(bottles), sum(liters) FROM lines").fetchone()
    check(tuple(totals[1:4]) == tuple(src), "fact totals differ from the clean lines")
    keys = ["rows", "net_sales_usd", "bottles", "liters", "gross_sales_usd", "returns_usd", "return_rows"]
    result = dict(zip(keys, totals))
    print(f"[OK] fact_sales: {result['rows']:,} lines; net sales ${result['net_sales_usd']:,.2f}; "
          f"{result['return_rows']:,} return lines (${result['returns_usd']:,.2f}); R14: no outlier removal")
    return result


def chain_coverage(con: duckdb.DuckDBPyConnection) -> dict:
    row = con.execute(
        """
        SELECT count(DISTINCT s.store_key) FILTER (WHERE s.is_chain),
               (SELECT count(*) FROM dim_store),
               sum(f.sales_usd) FILTER (WHERE s.is_chain) / sum(f.sales_usd)
        FROM fact_sales f JOIN dim_store s USING (store_key)
        """
    ).fetchone()
    print(f"[OK] R12 coverage: {row[0]:,} of {row[1]:,} stores in a chain; {float(row[2]):.1%} of net sales")
    return {"chain_stores": row[0], "stores": row[1], "chain_sales_share": round(float(row[2]), 4)}


# -------------------------------------------------------------- data quality
def build_data_quality(con: duckdb.DuckDBPyConnection) -> None:
    """Monthly Q01-Q04 for the Data Quality page (Power BI and Looker Studio).

    Sums are cast to DECIMAL(18, x) so they stay within the 28-digit decimal type of Power Query.
    """
    con.execute(
        """
        CREATE TABLE data_quality_month AS
        WITH m AS (
            SELECT strftime(sale_date, '%Y-%m') AS year_month, count(*) AS model_rows,
                   sum(sales_usd) AS model_sales_usd,
                   count(*) FILTER (WHERE invoice_id_era = 'line-level') AS line_level_id_rows,
                   count(*) FILTER (WHERE invoice_id_era = 'invoice-level') AS invoice_level_id_rows,
                   count(DISTINCT invoice_id) AS distinct_invoice_ids,
                   count(*) FILTER (WHERE abs(published_liters - CAST(liters AS DOUBLE)) > 0.01) AS liters_recomputed_rows,
                   round(sum(published_liters), 3) AS published_liters, sum(liters) AS model_liters
            FROM lines GROUP BY 1)
        SELECT CAST(p.year_month || '-01' AS DATE) AS month_start, p.year_month,
               p.published_rows, m.model_rows, p.published_rows - m.model_rows AS duplicate_rows_removed,
               CAST(p.published_sales_usd AS DECIMAL(18, 2)) AS published_sales_usd,
               CAST(m.model_sales_usd AS DECIMAL(18, 2)) AS model_sales_usd,
               CAST(p.published_sales_usd - m.model_sales_usd AS DECIMAL(18, 2)) AS duplicate_sales_usd_removed,
               m.line_level_id_rows, m.invoice_level_id_rows, m.distinct_invoice_ids,
               m.liters_recomputed_rows, m.published_liters, CAST(m.model_liters AS DECIMAL(18, 3)) AS model_liters
        FROM dq_published p JOIN m USING (year_month)
        ORDER BY 1
        """
    )
    q = con.execute(
        "SELECT sum(duplicate_rows_removed), sum(duplicate_sales_usd_removed), sum(liters_recomputed_rows) FROM data_quality_month"
    ).fetchone()
    print(f"[OK] Q01-Q04: {q[0]:,} duplicate rows (${q[1]:,.2f}) removed; {q[2]:,} rows with recomputed liters")


# ------------------------------------------------------------------- outputs
MODEL_TABLES = ("fact_sales", "dim_date", "dim_store", "dim_item", "dim_vendor", "dim_category", "data_quality_month")

LOOKER_QUERIES = {
    "sales_by_region_month": """
        SELECT d.month_start, d.year, s.county, s.chain, c.family,
               {measures}
        FROM fact_sales f JOIN dim_date d USING (date_key) JOIN dim_store s USING (store_key)
        JOIN dim_category c USING (category_key)
        GROUP BY ALL ORDER BY ALL""",
    "sales_by_product_month": """
        SELECT d.month_start, d.year, c.family, c.category_name, v.vendor_name,
               i.item_no, i.item_description, {measures}
        FROM fact_sales f JOIN dim_date d USING (date_key) JOIN dim_item i USING (item_key)
        JOIN dim_vendor v USING (vendor_key) JOIN dim_category c USING (category_key)
        GROUP BY ALL ORDER BY ALL""",
    "store_lifecycle_year": """
        WITH y AS (SELECT store_key, d.year, sum(sales_usd) AS net_sales_usd
                   FROM fact_sales f JOIN dim_date d USING (date_key) GROUP BY ALL),
        grid AS (SELECT s.store_key, yr.year FROM dim_store s
                 CROSS JOIN (SELECT DISTINCT year FROM dim_date) yr),
        a AS (SELECT g.store_key, g.year, coalesce(y.net_sales_usd, 0) AS net_sales_usd,
                     coalesce(y.net_sales_usd, 0) > 0 AS active
              FROM grid g LEFT JOIN y USING (store_key, year)),
        l AS (SELECT *, lag(active) OVER (PARTITION BY store_key ORDER BY year) AS active_prior_year FROM a)
        SELECT s.store_no, s.store_name, s.chain, s.county, l.year, l.net_sales_usd,
               CAST(l.active AS INTEGER) AS is_active,
               CAST(l.year IN {years} AND l.active AND NOT l.active_prior_year AS INTEGER) AS is_new,
               CAST(l.year IN {years} AND l.active AND l.active_prior_year AS INTEGER) AS is_retained,
               CAST(l.year IN {years} AND NOT l.active AND l.active_prior_year AS INTEGER) AS is_lost,
               CASE WHEN l.year NOT IN {years} THEN CASE WHEN l.active THEN 'Active' ELSE 'Inactive' END
                    WHEN l.active AND l.active_prior_year THEN 'Retained'
                    WHEN l.active THEN 'New'
                    WHEN l.active_prior_year THEN 'Lost'
                    ELSE 'Inactive' END AS status
        FROM l JOIN dim_store s USING (store_key)
        WHERE l.active OR l.active_prior_year OR l.net_sales_usd <> 0
        ORDER BY s.store_no, l.year""",
    "data_quality_month": "SELECT * FROM data_quality_month ORDER BY month_start",
}
MEASURES = """sum(sales_usd) FILTER (WHERE bottles > 0) AS gross_sales_usd,
               coalesce(-sum(sales_usd) FILTER (WHERE bottles < 0), 0) AS returns_usd,
               sum(sales_usd) AS net_sales_usd, sum(bottles) AS bottles, sum(liters) AS liters,
               count(*) AS lines"""


def write_model(con: duckdb.DuckDBPyConnection) -> None:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for t in MODEL_TABLES:
        order = "ORDER BY sales_line_id" if t == "fact_sales" else ""
        out = MODEL_DIR / f"{t}.parquet"
        con.execute(f"COPY (SELECT * FROM {t} {order}) TO '{sql_path(out)}' (FORMAT parquet, COMPRESSION zstd)")
    size = sum((MODEL_DIR / f"{t}.parquet").stat().st_size for t in MODEL_TABLES)
    print(f"[OK] model: {len(MODEL_TABLES)} Parquet files in data/processed/model/ ({size / 1e6:,.1f} MB)")


def write_looker(con: duckdb.DuckDBPyConnection, fact: dict) -> dict:
    LOOKER_DIR.mkdir(parents=True, exist_ok=True)
    years = str(LIFECYCLE_YEARS) if len(LIFECYCLE_YEARS) > 1 else f"({LIFECYCLE_YEARS[0]})"
    info = {}
    for name, query in LOOKER_QUERIES.items():
        sql = query.format(measures=MEASURES, years=years)
        con.execute(f"CREATE OR REPLACE TEMP VIEW v_{name} AS {sql}")
        cols = [r[0] for r in con.execute(f"DESCRIBE v_{name}").fetchall()]
        bad = [c for c in cols if not SNAKE_CASE.match(c)]
        check(not bad, f"{name}: column names not snake_case: {bad}")
        if "lines" in cols:  # additive extracts must add up to the fact table
            t = con.execute(f"SELECT sum(net_sales_usd), sum(bottles), sum(liters), sum(lines) FROM v_{name}").fetchone()
            check(t == (fact["net_sales_usd"], fact["bottles"], fact["liters"], fact["rows"]),
                  f"{name}: totals do not reconcile with fact_sales")
        if name == "store_lifecycle_year":
            t = scalar(con, f"SELECT sum(net_sales_usd) FROM v_{name}")
            check(t == fact["net_sales_usd"], f"{name}: net sales do not reconcile with fact_sales")
        out = LOOKER_DIR / f"{name}.csv"
        con.execute(f"COPY (SELECT * FROM v_{name}) TO '{sql_path(out)}' (FORMAT csv, HEADER, DELIMITER ',')")
        size = out.stat().st_size
        check(size <= LOOKER_MAX_BYTES, f"{out.name} is {size / 1e6:,.1f} MB (> 100 MB Looker Studio limit)")
        rows = scalar(con, f"SELECT count(*) FROM v_{name}")
        info[name] = {"rows": rows, "mb": round(size / 1e6, 1)}
        print(f"[OK] looker/{out.name}: {rows:,} rows, {size / 1e6:,.1f} MB")
    lc = con.execute(
        "SELECT year, sum(is_active), sum(is_new), sum(is_lost) FROM v_store_lifecycle_year GROUP BY 1 ORDER BY 1"
    ).fetchall()
    print("[OK] lifecycle (year: active / new / lost): " + "; ".join(f"{y}: {a:,} / {n:,} / {l:,}" for y, a, n, l in lc))
    info["lifecycle"] = {str(y): {"active": a, "new": n, "lost": l} for y, a, n, l in lc}
    return info


def write_sample(con: duckdb.DuckDBPyConnection) -> None:
    """ESP-DATOS-02: one full month of the fact plus the dimension rows it uses."""
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    month_key = int(SAMPLE_MONTH.replace("-", ""))
    con.execute(f"CREATE TEMP VIEW s_fact AS SELECT * FROM fact_sales WHERE date_key // 100 = {month_key} ORDER BY sales_line_id")
    queries = {
        "fact_sales": "SELECT * FROM s_fact",
        "dim_date": f"SELECT * FROM dim_date WHERE date_key // 100 = {month_key}",
        "dim_store": "SELECT * FROM dim_store WHERE store_key IN (SELECT store_key FROM s_fact) ORDER BY store_key",
        "dim_item": "SELECT * FROM dim_item WHERE item_key IN (SELECT item_key FROM s_fact) ORDER BY item_key",
        "dim_vendor": "SELECT * FROM dim_vendor WHERE vendor_key IN (SELECT vendor_key FROM s_fact) ORDER BY vendor_key",
        "dim_category": "SELECT * FROM dim_category WHERE category_key IN (SELECT category_key FROM s_fact) ORDER BY category_key",
    }
    total = 0
    for name, sql in queries.items():
        out = SAMPLE_DIR / f"sample_{SAMPLE_MONTH}_{name}.csv"
        con.execute(f"COPY ({sql}) TO '{sql_path(out)}' (FORMAT csv, HEADER)")
        total += out.stat().st_size
    check(total <= 50 * 1024 * 1024, f"sample is {total / 1e6:,.1f} MB (> 50 MB, ESP-DATOS-02)")
    print(f"[OK] sample: {len(queries)} CSV for {SAMPLE_MONTH} in data/sample/ ({total / 1e6:,.1f} MB)")


# ---------------------------------------------------------------------- main
def main() -> int:
    restage = "--restage" in sys.argv
    start = time.perf_counter()
    TMP_DIR.mkdir(exist_ok=True)
    con = duckdb.connect()
    con.execute(f"SET temp_directory = '{sql_path(TMP_DIR)}'")
    con.execute("SET preserve_insertion_order = false")
    # R10: trim, collapse inner whitespace, upper-case.
    con.execute(r"CREATE MACRO norm(x) AS upper(trim(regexp_replace(x, '\s+', ' ', 'g')))")
    try:
        files = ensure_staging(con, restage)
        summary = {"staging_files": [f.name for f in files], "scope": [DATE_MIN, DATE_MAX]}
        summary["lines"] = load_lines(con, files)
        summary["dimensions"] = build_dimensions(con)
        fact = build_fact(con)
        summary["fact"] = {k: (float(v) if not isinstance(v, int) else v) for k, v in fact.items()}
        summary["chains"] = chain_coverage(con)
        build_data_quality(con)
        write_model(con)
        summary["looker"] = write_looker(con, fact)
        write_sample(con)
    except PipelineError as exc:
        print(f"[FAIL] {exc}")
        return 1
    except duckdb.ConversionException as exc:  # R03: a value could not be converted
        print(f"[FAIL] R03: a cast failed -> {exc}")
        return 1
    summary["duckdb_version"] = duckdb.__version__
    summary["seconds"] = round(time.perf_counter() - start, 1)
    out = ROOT / "data" / "processed" / "build_summary.json"
    out.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(f"\nModel built in {summary['seconds']:,.0f} s. Summary: data/processed/build_summary.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
