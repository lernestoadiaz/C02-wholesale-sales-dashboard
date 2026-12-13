"""KPI reconciliation (C02-T13): Power BI (DAX) and Looker Studio vs the SQL reference.

Layers (spec section 7, D-C02-09):
  L1  Power BI checkpoints      99 measure/filter pairs, DAX vs SQL (counts identical, amounts <= $0.01)
  L2  Power BI month x family   396 rows x 4 measures, DAX vs SQL (lines/bottles identical, net sales <= $0.01)
  L3  Looker sources            the 4 Looker CSVs, through the Looker field formulas, vs SQL (runs without Power BI)
  L4  Looker report vs Power BI values read from the published report, relative difference <= 0.01 %

Subcommands (run from the case root, after src/build_model.py and src/kpi_reference.py):
  python src/reconcile_kpis.py queries   write powerbi/reconciliation_queries.dax (2 DAX queries to run in Power BI Desktop)
  python src/reconcile_kpis.py compare   run every layer that has its input and write
                                         reports/kpi_reconciliation.md and reports/kpi_reconciliation_detail.csv

Inputs for L1/L2/L4 go in reports/reconciliation_inputs/ (see powerbi/reconciliation_queries.dax):
  powerbi_checkpoints.csv   columns power_bi_filter, measure, power_bi_value
  powerbi_month_family.csv  columns year_month, family, net_sales_usd, liters, bottles, sales_lines
  looker_report_values.csv  columns power_bi_filter, measure, looker_value[, display_decimals, unit]
Power BI exports may be comma- or tab-separated; column names such as dim_date[year_month] or [net_sales_usd] are accepted.
"""
from __future__ import annotations

import csv
import io
import re
import sys
from datetime import date
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
INPUTS = REPORTS / "reconciliation_inputs"
LOOKER = ROOT / "data" / "processed" / "looker"
DAX_OUT = ROOT / "powerbi" / "reconciliation_queries.dax"

AMOUNT_TOL = 0.01      # D-C02-09: amounts within $0.01
LITERS_TOL = 0.0011    # liters carry 3 decimals
RATIO_TOL = 1e-6       # percentages and shares (SQL reference is rounded to 8 decimals)
LOOKER_REL_TOL = 1e-4  # D-C02-09: Looker within 0.01 % of Power BI


# ------------------------------------------------------------------ measure types
def kind(measure: str) -> str:
    """count | amount | liters | ratio, for tolerance selection."""
    m = measure
    if m.endswith("%"):
        return "ratio"
    if m.startswith("Liters Sold"):
        return "liters"
    if m in ("Sales Lines", "Bottles Sold", "Active Stores", "New Stores", "Retained Stores", "Lost Stores",
             "Published Rows", "Model Rows", "Duplicate Rows Removed", "Line-level ID Rows",
             "Invoice-level ID Rows", "Recomputed Liters Rows") or m.startswith("Active Stores "):
        return "count"
    return "amount"


def tolerance(measure: str) -> float:
    return {"count": 0.0, "amount": AMOUNT_TOL, "liters": LITERS_TOL, "ratio": RATIO_TOL}[kind(measure)]


def num(x):
    """Parse a number from a CSV cell: blank -> None; tolerates $, %, spaces and thousands separators."""
    if x is None:
        return None
    s = str(x).strip().replace(" ", "").replace(" ", "").replace("$", "").replace("%", "")
    if s == "" or s.lower() in ("null", "nan", "blank", "(blank)"):
        return None
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", "") if re.fullmatch(r"-?\d{1,3}(,\d{3})+", s) else s.replace(",", ".")
    return float(s)


def read_table(path: Path) -> list[dict]:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeError:
            continue
    first = text.splitlines()[0]
    delim = "\t" if first.count("\t") > first.count(",") else ","
    rows = list(csv.DictReader(io.StringIO(text), delimiter=delim))
    out = []
    for r in rows:
        # dim_date[year_month] / [net_sales_usd] -> year_month / net_sales_usd
        out.append({re.sub(r"^.*\[(.*)\]$", r"\1", k.strip()): (v.strip() if isinstance(v, str) else v) for k, v in r.items()})
    return out


# ------------------------------------------------------------------ L0: reference
def load_reference():
    ref = {}
    with (REPORTS / "kpi_reference_values.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            ref[(r["power_bi_filter"], r["measure"])] = num(r["sql_value"])
    mf = {}
    with (REPORTS / "kpi_reference_month_family.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            mf[(r["year_month"], r["family"])] = {k: num(r[k]) for k in ("net_sales_usd", "liters", "bottles", "sales_lines")}
    return ref, mf


# ------------------------------------------------------------------ queries
def dax_filters(flt: str) -> list[str]:
    if flt == "(no filter)":
        return []
    out = []
    for col, val in re.findall(r"(\w+\[\w+\]) = (.+?)(?=, \w+\[\w+\] = |$)", flt):
        out.append(f"{col} = {val}" if re.fullmatch(r"-?\d+(\.\d+)?", val) else f'{col} = "{val.replace(chr(34), chr(34) * 2)}"')
    return out


def write_queries() -> None:
    ref, _ = load_reference()
    rows = []
    for (flt, m), _v in ref.items():
        f = dax_filters(flt)
        expr = f"CALCULATE ( [{m}], {', '.join(f)} )" if f else f"[{m}]"
        rows.append(f'        ROW ( "power_bi_filter", "{flt.replace(chr(34), chr(34) * 2)}", "measure", "{m}", '
                    f'"power_bi_value", CONVERT ( {expr}, DOUBLE ) )')
    q1 = "EVALUATE\nUNION (\n" + ",\n".join(rows) + "\n)\nORDER BY [power_bi_filter], [measure]"
    q2 = """EVALUATE
SUMMARIZECOLUMNS (
    dim_date[year_month],
    dim_category[family],
    "net_sales_usd", CONVERT ( [Net Sales], DOUBLE ),
    "liters", CONVERT ( [Liters Sold], DOUBLE ),
    "bottles", CONVERT ( [Bottles Sold], DOUBLE ),
    "sales_lines", CONVERT ( [Sales Lines], DOUBLE )
)
ORDER BY dim_date[year_month], dim_category[family]"""
    header = f"""// C02-T13 · Reconciliation queries for Power BI Desktop (generated by src/reconcile_kpis.py; do not edit by hand).
// How to run:
//   1. Open powerbi/wholesale_sales_dashboard.pbip (or the .pbix) in Power BI Desktop, wait for the refresh, open DAX query view.
//   2. Paste QUERY 1, Run, and save the result grid as reports/reconciliation_inputs/powerbi_checkpoints.csv
//      (select all in the grid and copy, paste in a text file; tab- or comma-separated both work. DAX Studio's
//      Output > File also works). Expected: {len(rows)} rows, columns power_bi_filter, measure, power_bi_value.
//   3. Same for QUERY 2 -> reports/reconciliation_inputs/powerbi_month_family.csv (expected 396 rows).
//   4. python src/reconcile_kpis.py compare
// Values are converted to DOUBLE so that the export carries raw numbers, not the measure format strings.

// ===================== QUERY 1 · checkpoints ({len(rows)} measure/filter pairs, same as reports/kpi_reference_values.csv) =====================
{q1}

// ===================== QUERY 2 · month x family (same grain as reports/kpi_reference_month_family.csv) =====================
{q2}
"""
    DAX_OUT.write_text(header, encoding="utf-8")
    print(f"[OK] {DAX_OUT.relative_to(ROOT).as_posix()}: {len(rows)} checkpoint rows + month x family query")


# ------------------------------------------------------------------ L3: Looker sources
def looker_connection():
    con = duckdb.connect()
    for name, f, types in (("region", "sales_by_region_month.csv", ""), ("product", "sales_by_product_month.csv", ", types={'item_no': 'VARCHAR'}"),
                           ("life", "store_lifecycle_year.csv", ", types={'store_no': 'VARCHAR'}"), ("dq", "data_quality_month.csv", "")):
        p = LOOKER / f
        if not p.exists():
            raise SystemExit(f"[FAIL] {p.relative_to(ROOT).as_posix()} not found; run src/build_model.py first")
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_csv('{p.as_posix()}'{types})")
    con.execute("CREATE VIEW region_m AS SELECT *, substr(CAST(month_start AS VARCHAR), 1, 7) AS year_month FROM region")
    con.execute("CREATE VIEW product_m AS SELECT *, substr(CAST(month_start AS VARCHAR), 1, 7) AS year_month FROM product")
    return con


COLMAP = {"dim_date[year]": "year", "dim_date[year_month]": "year_month", "dim_category[family]": "family",
          "dim_store[chain]": "chain", "dim_vendor[vendor_name]": "vendor_name"}


def parse_filter(flt: str) -> dict:
    if flt == "(no filter)":
        return {}
    d = {}
    for col, val in re.findall(r"(\w+\[\w+\]) = (.+?)(?=, \w+\[\w+\] = |$)", flt):
        d[COLMAP[col]] = int(val) if re.fullmatch(r"\d+", val) else val
    return d


def where(d: dict) -> str:
    return " AND ".join(f"{k} = {v}" if isinstance(v, int) else f"{k} = '{v.replace(chr(39), chr(39) * 2)}'" for k, v in d.items()) or "TRUE"


def looker_eval(con, measure: str, flt: str):
    """Value of the Looker Studio field (formulas of looker/LOOKER_BUILD.md section 1.2) for a Power BI filter.
    Returns (value, None) or (None, reason) when the Looker version has no such measure/filter."""
    d = parse_filter(flt)
    src = "product_m" if "vendor_name" in d else "region_m"

    def agg(dd: dict):
        net, gross, ret, lit, bot, lines = con.execute(
            f"SELECT sum(net_sales_usd), sum(gross_sales_usd), sum(returns_usd), sum(liters), sum(bottles), sum(lines) "
            f"FROM {src} WHERE {where(dd)}").fetchone()
        div = lambda a, b: None if a is None or not b else float(a) / float(b)
        return {"Net Sales": net, "Gross Sales": gross, "Returns": ret, "Return Rate %": div(ret, gross),
                "Liters Sold": lit, "Bottles Sold": bot, "Price per Liter": div(net, lit), "Sales Lines": lines}

    def life(year: int):
        a, n, r, l, nn = con.execute(
            f"SELECT sum(is_active), sum(is_new), sum(is_retained), sum(is_lost), "
            f"sum(net_sales_usd) FILTER (WHERE is_new = 1) FROM life WHERE year = {year}").fetchone()
        return {"Active Stores": a, "New Stores": n, "Retained Stores": r, "Lost Stores": l, "New Stores Net Sales": nn}

    pct = lambda c, p: None if c is None or not p else (float(c) - float(p)) / float(p)

    # data quality (no filter)
    dqm = {"Published Rows": "published_rows", "Model Rows": "model_rows", "Duplicate Rows Removed": "duplicate_rows_removed",
           "Duplicate Value Removed": "duplicate_sales_usd_removed", "Line-level ID Rows": "line_level_id_rows",
           "Invoice-level ID Rows": "invoice_level_id_rows", "Recomputed Liters Rows": "liters_recomputed_rows"}
    if measure in dqm:
        return con.execute(f"SELECT sum({dqm[measure]}) FROM dq").fetchone()[0], None
    if measure in ("Top 10% Store Share", "Top 20 Vendor Share", "Net Sales per Active Store", "Lost Stores PY Net Sales"):
        return None, "not in the Looker version (spec section 3)"

    year, ym = d.get("year"), d.get("year_month")
    extra = {k: v for k, v in d.items() if k not in ("year", "year_month")}

    if measure in ("Category Mix %", "Store Mix %", "Vendor Mix %"):
        return float(agg(d)["Net Sales"]) / float(agg({"year": year})["Net Sales"]), None
    life_measures = ("Active Stores", "New Stores", "Retained Stores", "Lost Stores", "New Stores Net Sales")
    base_name = re.sub(r" (PY|PM|YoY %|MoM %|YTD|PY YTD|YTD vs PY %)$", "", measure)
    suffix = measure[len(base_name):].strip()

    if base_name in life_measures:
        if year is None or extra:
            return None, "lifecycle extract has no month or family filter"
        if suffix == "":
            return life(year)[base_name], None
        if base_name == "Active Stores" and suffix in ("PY", "YoY %"):
            cur, prev = life(year)[base_name], life(year - 1)[base_name]
            return (prev if suffix == "PY" else pct(cur, prev)), None
        return None, "lifecycle extract is annual"

    # additive / ratio measures from the sales extracts
    if suffix == "":
        return agg(d)[base_name], None
    if year is not None and ym is None:
        cur, prev = agg({**extra, "year": year})[base_name], agg({**extra, "year": year - 1})[base_name]
        return {"PY": prev, "YoY %": pct(cur, prev)}[suffix], None
    if ym is not None:
        y, m = int(ym[:4]), int(ym[5:])
        pm = f"{y if m > 1 else y - 1}-{(m - 1 or 12):02d}"
        if suffix in ("PM", "MoM %"):
            cur, prev = agg({**extra, "year_month": ym})[base_name], agg({**extra, "year_month": pm})[base_name]
            return (prev if suffix == "PM" else pct(cur, prev)), None

        def ytd(yy):
            return con.execute(
                f"SELECT sum(net_sales_usd), sum(liters) FROM region_m WHERE year = {yy} AND year_month <= '{yy}-{m:02d}'").fetchone()
        cur, prev = ytd(y), ytd(y - 1)
        pick = {"Net Sales": 0, "Liters Sold": 1}
        if base_name in pick:
            c, p = cur[pick[base_name]], prev[pick[base_name]]
        elif base_name == "Price per Liter":
            c, p = float(cur[0]) / float(cur[1]), float(prev[0]) / float(prev[1])
        else:
            return None, "not computed in the Looker version"
        return {"YTD": c, "PY YTD": p, "YTD vs PY %": pct(c, p)}[suffix], None
    return None, "filter not supported"


# ------------------------------------------------------------------ comparison helpers
def judge(measure: str, ref, obs, tol=None):
    """(status, diff). Identical blanks pass; one blank fails."""
    tol = tolerance(measure) if tol is None else tol
    if ref is None and obs is None:
        return "Pass", 0.0
    if ref is None or obs is None:
        return "Fail", None
    diff = abs(float(obs) - float(ref))
    return ("Pass" if diff <= tol + 1e-12 else "Fail"), diff


def main_compare() -> int:
    ref, mf = load_reference()
    detail: list[dict] = []
    layers: dict[str, dict] = {}

    def add(layer, key, measure, expected, observed, status, diff, tol, note=""):
        detail.append({"layer": layer, "key": key, "measure": measure, "expected": expected, "observed": observed,
                       "diff": diff, "tolerance": tol, "status": status, "note": note})

    def summary(layer, title, expect):
        rows = [r for r in detail if r["layer"] == layer]
        layers[layer] = {"title": title, "expect": expect, "total": len(rows),
                         "pass": sum(r["status"].startswith("Pass") for r in rows),
                         "fail": sum(r["status"] == "Fail" for r in rows),
                         "na": sum(r["status"] == "N/A" for r in rows)}

    # reference self-consistency: month x family ties to the checkpoints
    tot = sum(v["net_sales_usd"] for v in mf.values())
    st, df = judge("Net Sales", ref[("(no filter)", "Net Sales")], round(tot, 2))
    add("L0", "month x family total", "Net Sales", ref[("(no filter)", "Net Sales")], round(tot, 2), st, df, AMOUNT_TOL)
    st, df = judge("Sales Lines", ref[("(no filter)", "Sales Lines")], sum(v["sales_lines"] for v in mf.values()))
    add("L0", "month x family total", "Sales Lines", ref[("(no filter)", "Sales Lines")], sum(v["sales_lines"] for v in mf.values()), st, df, 0)
    summary("L0", "SQL reference ties (month x family = checkpoints)", 2)

    # L1 Power BI checkpoints
    p1 = INPUTS / "powerbi_checkpoints.csv"
    if p1.exists():
        got = {(r["power_bi_filter"], r["measure"]): num(r.get("power_bi_value")) for r in read_table(p1)}
        for (flt, m), v in ref.items():
            if (flt, m) not in got:
                add("L1", flt, m, v, None, "Fail", None, tolerance(m), "missing in the Power BI export")
                continue
            st, df = judge(m, v, got[(flt, m)])
            add("L1", flt, m, v, got[(flt, m)], st, df, tolerance(m))
        for k in set(got) - set(ref):
            add("L1", k[0], k[1], None, got[k], "Fail", None, None, "not in the SQL reference")
        summary("L1", "Power BI checkpoints vs SQL", len(ref))

    # L2 Power BI month x family
    p2 = INPUTS / "powerbi_month_family.csv"
    if p2.exists():
        got = {(r["year_month"], r["family"]): {k: num(r.get(k)) for k in ("net_sales_usd", "liters", "bottles", "sales_lines")} for r in read_table(p2)}
        for key, v in mf.items():
            for col, m in (("net_sales_usd", "Net Sales"), ("liters", "Liters Sold"), ("bottles", "Bottles Sold"), ("sales_lines", "Sales Lines")):
                o = got.get(key, {}).get(col)
                st, df = judge(m, v[col], o)
                add("L2", f"{key[0]} | {key[1]}", m, v[col], o, st, df, tolerance(m), "" if key in got else "row missing")
        for key in set(got) - set(mf):
            add("L2", f"{key[0]} | {key[1]}", "row", None, None, "Fail", None, None, "not in the SQL reference")
        summary("L2", "Power BI month x family vs SQL", len(mf) * 4)

    # L3 Looker sources
    con = looker_connection()
    for (flt, m), v in ref.items():
        val, why = looker_eval(con, m, flt)
        if why:
            add("L3", flt, m, v, None, "N/A", None, None, why)
            continue
        st, df = judge(m, v, None if val is None else float(val))
        add("L3", flt, m, v, None if val is None else float(val), st, df, tolerance(m))
    for src in ("region_m", "product_m"):
        rows = con.execute(f"SELECT year_month, family, sum(net_sales_usd), sum(liters), sum(bottles), sum(lines) FROM {src} GROUP BY ALL").fetchall()
        got = {(r[0], r[1]): dict(zip(("net_sales_usd", "liters", "bottles", "sales_lines"), r[2:])) for r in rows}
        layer_key = f"month x family ({src.replace('_m', '')} extract)"
        for key, v in mf.items():
            for col, m in (("net_sales_usd", "Net Sales"), ("liters", "Liters Sold"), ("bottles", "Bottles Sold"), ("sales_lines", "Sales Lines")):
                o = got.get(key, {}).get(col)
                st, df = judge(m, v[col], None if o is None else float(o))
                add("L3", f"{key[0]} | {key[1]}", m, v[col], None if o is None else float(o), st, df, tolerance(m), layer_key)
    summary("L3", "Looker source CSVs through the Looker formulas vs SQL", sum(1 for r in detail if r["layer"] == "L3" and r["status"] != "N/A"))

    # L4 Looker report vs Power BI
    p4 = INPUTS / "looker_report_values.csv"
    if p4.exists():
        pbi = {}
        if p1.exists():
            pbi = {(r["power_bi_filter"], r["measure"]): num(r.get("power_bi_value")) for r in read_table(p1)}
        for r in read_table(p4):
            key = (r["power_bi_filter"], r["measure"])
            lv, base = num(r.get("looker_value")), pbi.get(key, ref.get(key))
            basis = "Power BI" if key in pbi else "SQL (Power BI export missing)"
            if lv is None or base is None:
                add("L4", key[0], key[1], base, lv, "Fail", None, LOOKER_REL_TOL, f"blank value; basis {basis}")
                continue
            rel = abs(lv - base) / abs(base) if base else abs(lv)
            st, note = ("Pass", "") if rel <= LOOKER_REL_TOL else ("Fail", "")
            dec = num(r.get("display_decimals"))
            if st == "Fail" and dec is not None:
                half = 0.5 * 10 ** (-dec) / (100 if (r.get("unit") or "").strip() == "%" else 1)
                if abs(lv - base) <= half + 1e-12:
                    st, note = "Pass (display-limited)", f"within the display rounding of the Looker visual ({int(dec)} decimals)"
            add("L4", key[0], key[1], base, lv, st, rel, LOOKER_REL_TOL, f"basis {basis}; {note}".strip("; "))
        summary("L4", "Looker Studio report vs Power BI", len(num_rows(p4)))

    write_outputs(detail, layers)
    fails = sum(l["fail"] for l in layers.values())
    print(f"[{'FAIL' if fails else 'OK'}] layers run: {', '.join(layers)}; failures: {fails}")
    return 1 if fails else 0


def num_rows(p):
    return read_table(p)


def write_outputs(detail, layers):
    fields = ["layer", "key", "measure", "expected", "observed", "diff", "tolerance", "status", "note"]
    with (REPORTS / "kpi_reconciliation_detail.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in detail:
            w.writerow({k: ("" if r[k] is None else r[k]) for k in fields})
    names = {"L0": "SQL reference ties", "L1": "Power BI checkpoints vs SQL", "L2": "Power BI month x family vs SQL",
             "L3": "Looker source CSVs vs SQL", "L4": "Looker report vs Power BI"}
    lines = [f"# C02 · KPI reconciliation report (C02-T13)", "",
             f"> Generated by `src/reconcile_kpis.py` on {date.today().isoformat()}. Detail per check: `reports/kpi_reconciliation_detail.csv`.",
             "> Tolerances (spec section 7, `D-C02-09`): counts identical; amounts <= $0.01 (liters <= 0.001); percentages <= 1e-6 absolute; Looker vs Power BI <= 0.01 % relative.", "",
             "## Summary", "", "| Layer | Check | Checks run | Pass | Fail | Not applicable | Status |", "|---|---|---|---|---|---|---|"]
    for k in ("L0", "L1", "L2", "L3", "L4"):
        if k in layers:
            l = layers[k]
            status = "Fail" if l["fail"] else "Pass"
            lines.append(f"| {k} | {names[k]} | {l['total'] - l['na']} | {l['pass']} | {l['fail']} | {l['na']} | {status} |")
        else:
            lines.append(f"| {k} | {names[k]} | 0 | 0 | 0 | 0 | Pending (input missing) |")
    fails = [r for r in detail if r["status"] == "Fail"]
    lines += ["", "## Failures", ""]
    if fails:
        lines += ["| Layer | Key | Measure | Expected | Observed | Diff | Note |", "|---|---|---|---|---|---|---|"]
        for r in fails[:60]:
            lines.append(f"| {r['layer']} | {r['key']} | {r['measure']} | {r['expected']} | {r['observed']} | {r['diff']} | {r['note']} |")
        if len(fails) > 60:
            lines.append(f"| … | {len(fails) - 60} more in the detail CSV | | | | | |")
    else:
        lines.append("None in the layers that ran.")
    na = sorted({(r["measure"], r["note"]) for r in detail if r["layer"] == "L3" and r["status"] == "N/A"})
    if na:
        lines += ["", "## Not applicable to Looker (L3)", "", "| Measure | Reason |", "|---|---|"] + [f"| {m} | {n} |" for m, n in na]
    (REPORTS / "kpi_reconciliation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "queries":
        write_queries()
    elif cmd == "compare":
        sys.exit(main_compare())
    else:
        raise SystemExit(__doc__)
