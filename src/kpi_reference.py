"""SQL reference values for the Power BI measures (C02-T10 check, C02-T13 reconciliation).

Recomputes the KPIs of reports/kpi_catalog.md with DuckDB directly from the model
Parquet files (data/processed/model/), independently of the DAX in powerbi/model.tmdl.

Outputs (reports/):
  kpi_reference_values.csv        checkpoints: one value per measure and Power BI filter
  kpi_reference_month_family.csv  net sales, liters, bottles and lines by month and family

Usage (from the case root, after src/build_model.py):  python src/kpi_reference.py
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "data" / "processed" / "model"
REPORTS = ROOT / "reports"

YEARS = (2023, 2024, 2025)
MONTH_CHECK = "2025-12"  # month-over-month checkpoint
YTD_CHECK = "2025-06"  # year-to-date checkpoint (Jan-Jun 2025 vs Jan-Jun 2024)


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    for t in ("fact_sales", "dim_date", "dim_store", "dim_item", "dim_vendor", "dim_category", "data_quality_month"):
        path = MODEL / f"{t}.parquet"
        if not path.exists():
            raise SystemExit(f"[FAIL] {path.relative_to(ROOT).as_posix()} not found; run src/build_model.py first")
        con.execute(f"CREATE VIEW {t} AS SELECT * FROM '{path.as_posix()}'")
    con.execute(
        """
        CREATE VIEW f AS
        SELECT f.*, d.date, d.year, d.year_month, s.chain, c.family, v.vendor_name
        FROM fact_sales f JOIN dim_date d USING (date_key) JOIN dim_store s USING (store_key)
        JOIN dim_category c USING (category_key) JOIN dim_vendor v USING (vendor_key)
        """
    )
    return con


def one(con, sql: str):
    return con.execute(sql).fetchone()[0]


def base(con, where: str) -> dict:
    """Additive KPIs and store/vendor KPIs for one filter (a SQL predicate on view f)."""
    r = con.execute(
        f"""
        SELECT sum(sales_usd), sum(sales_usd) FILTER (WHERE NOT is_return),
               -sum(sales_usd) FILTER (WHERE is_return), sum(liters), sum(bottles), count(*)
        FROM f WHERE {where}
        """
    ).fetchone()
    net, gross, returns, liters, bottles, lines = r
    active = one(con, f"SELECT count(*) FROM (SELECT store_key FROM f WHERE {where} GROUP BY 1 HAVING sum(sales_usd) > 0)")
    top10 = one(
        con,
        f"""
        WITH s AS (SELECT store_key, sum(sales_usd) AS net FROM f WHERE {where} GROUP BY 1 HAVING net > 0),
             r AS (SELECT net, row_number() OVER (ORDER BY net DESC) AS rn, count(*) OVER () AS n FROM s)
        SELECT sum(net) FILTER (WHERE rn <= ceil(n / 10.0)) FROM r
        """,
    )
    top20 = one(
        con,
        f"""
        SELECT sum(net) FROM (SELECT vendor_key, sum(sales_usd) AS net FROM f WHERE {where}
                              GROUP BY 1 ORDER BY net DESC LIMIT 20)
        """,
    )
    div = lambda a, b: None if a is None or not b else float(a) / float(b)
    return {
        "Net Sales": net, "Gross Sales": gross, "Returns": returns, "Return Rate %": div(returns, gross),
        "Liters Sold": liters, "Bottles Sold": bottles, "Price per Liter": div(net, liters), "Sales Lines": lines,
        "Active Stores": active, "Net Sales per Active Store": div(net, active),
        "Top 10% Store Share": div(top10, net), "Top 20 Vendor Share": div(top20, net),
    }


def lifecycle(con, year: int) -> dict:
    r = con.execute(
        f"""
        WITH y AS (SELECT store_key, year, sum(sales_usd) AS net FROM f GROUP BY ALL),
             s AS (SELECT DISTINCT store_key FROM dim_store),
             g AS (SELECT s.store_key, cy.net AS cy, py.net AS py FROM s
                   LEFT JOIN y cy ON cy.store_key = s.store_key AND cy.year = {year}
                   LEFT JOIN y py ON py.store_key = s.store_key AND py.year = {year - 1})
        SELECT count(*) FILTER (WHERE cy > 0 AND coalesce(py, 0) <= 0),
               count(*) FILTER (WHERE cy > 0 AND py > 0),
               count(*) FILTER (WHERE coalesce(cy, 0) <= 0 AND py > 0),
               sum(cy) FILTER (WHERE cy > 0 AND coalesce(py, 0) <= 0),
               sum(py) FILTER (WHERE coalesce(cy, 0) <= 0 AND py > 0)
        FROM g
        """
    ).fetchone()
    keys = ["New Stores", "Retained Stores", "Lost Stores", "New Stores Net Sales", "Lost Stores PY Net Sales"]
    return dict(zip(keys, r))


def pct(cur, prev):
    return None if cur is None or not prev else (float(cur) - float(prev)) / float(prev)


def main() -> int:
    con = connect()
    rows: list[tuple[str, str, object]] = []  # (power_bi_filter, measure, value)
    add = lambda flt, d: rows.extend((flt, k, v) for k, v in d.items())

    add("(no filter)", {k: v for k, v in base(con, "TRUE").items() if k in ("Net Sales", "Sales Lines", "Liters Sold")})
    by_year = {y: base(con, f"year = {y}") for y in YEARS}
    for y in YEARS:
        flt = f"dim_date[year] = {y}"
        add(flt, by_year[y])
        if y - 1 in by_year:
            prev = by_year[y - 1]
            for m in ("Net Sales", "Liters Sold", "Price per Liter", "Active Stores"):
                add(flt, {f"{m} PY": prev[m], f"{m} YoY %": pct(by_year[y][m], prev[m])})
            add(flt, lifecycle(con, y))

    # Month-over-month at MONTH_CHECK; PM = previous calendar month.
    y, m = map(int, MONTH_CHECK.split("-"))
    pm = f"{y if m > 1 else y - 1}-{(m - 1 or 12):02d}"
    cur, prev = base(con, f"year_month = '{MONTH_CHECK}'"), base(con, f"year_month = '{pm}'")
    for k in ("Net Sales", "Liters Sold", "Price per Liter", "Active Stores"):
        add(f"dim_date[year_month] = {MONTH_CHECK}", {k: cur[k], f"{k} PM": prev[k], f"{k} MoM %": pct(cur[k], prev[k])})

    # Year-to-date at YTD_CHECK vs the same months one year earlier.
    y, m = map(int, YTD_CHECK.split("-"))
    ytd = base(con, f"year = {y} AND year_month <= '{YTD_CHECK}'")
    py_ytd = base(con, f"year = {y - 1} AND year_month <= '{y - 1}-{m:02d}'")
    for k in ("Net Sales", "Liters Sold", "Price per Liter", "Active Stores"):
        add(f"dim_date[year_month] = {YTD_CHECK}",
            {f"{k} YTD": ytd[k], f"{k} PY YTD": py_ytd[k], f"{k} YTD vs PY %": pct(ytd[k], py_ytd[k])})

    # Mix shares (2025): largest family, chain and vendor.
    total25 = by_year[2025]["Net Sales"]
    for col, measure, label in (("family", "Category Mix %", "dim_category[family]"),
                                ("chain", "Store Mix %", "dim_store[chain]"),
                                ("vendor_name", "Vendor Mix %", "dim_vendor[vendor_name]")):
        name, net = con.execute(f"SELECT {col}, sum(sales_usd) FROM f WHERE year = 2025 GROUP BY 1 ORDER BY 2 DESC LIMIT 1").fetchone()
        add(f"dim_date[year] = 2025, {label} = {name}", {measure: float(net) / float(total25)})

    dq = con.execute(
        """SELECT sum(published_rows), sum(model_rows), sum(duplicate_rows_removed), sum(duplicate_sales_usd_removed),
                  sum(line_level_id_rows), sum(invoice_level_id_rows), sum(liters_recomputed_rows) FROM data_quality_month"""
    ).fetchone()
    add("(no filter)", dict(zip(["Published Rows", "Model Rows", "Duplicate Rows Removed", "Duplicate Value Removed",
                                 "Line-level ID Rows", "Invoice-level ID Rows", "Recomputed Liters Rows"], dq)))

    REPORTS.mkdir(exist_ok=True)
    out = REPORTS / "kpi_reference_values.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["power_bi_filter", "measure", "sql_value"])
        for flt, k, v in rows:
            w.writerow([flt, k, "" if v is None else (round(v, 8) if isinstance(v, float) else v)])
    print(f"[OK] reports/{out.name}: {len(rows)} checkpoints")

    out2 = REPORTS / "kpi_reference_month_family.csv"
    con.execute(
        f"""COPY (SELECT year_month, family, sum(sales_usd) AS net_sales_usd, sum(liters) AS liters,
                         sum(bottles) AS bottles, count(*) AS sales_lines
                  FROM f GROUP BY ALL ORDER BY ALL) TO '{out2.as_posix()}' (FORMAT csv, HEADER)"""
    )
    n = one(con, f"SELECT count(*) FROM read_csv('{out2.as_posix()}')")
    print(f"[OK] reports/{out2.name}: {n} rows (month x family)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
