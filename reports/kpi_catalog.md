# KPI Catalog — Wholesale Sales Dashboard

> Status: **v1.0** (C02-T15). Measure names and formulas match `powerbi/model.tmdl` (the source of truth for DAX); SQL equivalents and reference values come from `src/kpi_reference.py`; reconciliation results are in `kpi_reconciliation.md` (C02-T13).
> Source: Iowa Liquor Sales 2023–2025 (Iowa Department of Revenue, CC BY 4.0), deduplicated. Scenario: commercial team of a liquor wholesaler selling to ~2,200 stores.

## Conventions

- Fact grain: one invoice line (`fact_sales`). Measures: `sales_usd` (revenue of record, `sales_dollars`), `bottles`, `liters` (= bottles × bottle volume ml / 1000, recomputed because published liters are rounded in Nov–Dec 2025).
- A line with `bottles < 0` is a return/credit.
- Periods use the date dimension (`dim_date`, marked as date table). "Prior year" = same period one year earlier.
- New, retained and lost store KPIs (K09–K10, K15–K17) need exactly one year selected and start in 2024 (2023 has no prior year in scope); they return blank otherwise.
- "Active" means net sales > 0 in the period; store lifecycle is evaluated per calendar year (`data_model.md` §3).
- Reference values below are 2025 unless stated, from `kpi_reference_values.csv`.

## Core KPIs

| ID | KPI | Business definition | Formula (DAX) | SQL equivalent (reconciliation) |
|---|---|---|---|---|
| K01 | Gross Sales | Value of shipped product before returns | `CALCULATE(SUM(fact_sales[sales_usd]), KEEPFILTERS(fact_sales[is_return] = FALSE()))` | `SUM(sales_usd) FILTER (WHERE bottles > 0)` |
| K02 | Returns | Value of returned product (positive number) | `-CALCULATE(SUM(fact_sales[sales_usd]), KEEPFILTERS(fact_sales[is_return] = TRUE()))` | `-SUM(sales_usd) FILTER (WHERE bottles < 0)` |
| K03 | Return Rate % | Share of gross sales that came back | `DIVIDE([Returns], [Gross Sales])` | `K02 / K01` |
| K04 | Net Sales | Revenue after returns | `SUM(fact_sales[sales_usd])` | `SUM(sales_usd)` |
| K05 | Liters Sold | Net volume in liters | `SUM(fact_sales[liters])` | `SUM(bottles * bottle_volume_ml / 1000)` |
| K06 | Bottles Sold | Net bottles | `SUM(fact_sales[bottles])` | `SUM(bottles)` |
| K07 | Price per Liter | Average revenue per liter (premiumization signal) | `DIVIDE([Net Sales], [Liters Sold])` | `K04 / K05` |
| K08 | Active Stores | Stores with net sales > 0 in the period | `COUNTROWS(FILTER(VALUES(dim_store[store_key]), [Net Sales] > 0))` | `COUNT(DISTINCT store_no) FILTER (net > 0)` by period |
| K09 | New Stores | Active in year Y, not active in Y−1 (from 2024) | `COUNTROWS(FILTER(_stores, [@cy] > 0 && NOT([@py] > 0)))`, where `@cy` / `@py` = store Net Sales in the selected year / prior year | `count(*) FILTER (WHERE cy > 0 AND coalesce(py,0) <= 0)` over stores × year |
| K10 | Lost Stores | Active in Y−1, not active in Y (from 2024) | Same pattern: `NOT([@cy] > 0) && [@py] > 0` | `count(*) FILTER (WHERE coalesce(cy,0) <= 0 AND py > 0)` |
| K11 | Net Sales per Active Store | Average purchase value per active customer | `DIVIDE([Net Sales], [Active Stores])` | `K04 / K08` |
| K12 | Top-10 % Store Share | Share of net sales from the top 10 % of active stores by net sales (store count rounded up) | `TOPN(ROUNDUP(n / 10, 0))` over active stores, ÷ `[Net Sales]` | `ROW_NUMBER()` over store net sales > 0, rank ≤ `ceil(n / 10)` |
| K13 | Top-20 Vendor Share | Share of net sales from the 20 largest vendors | `TOPN(20)` over vendor net sales, ÷ `[Net Sales]` | `ROW_NUMBER()` over vendor net sales |
| K14 | Category / Vendor / Store Mix % | Share of net sales by category (or family), vendor or store | `Category Mix %`, `Vendor Mix %`, `Store Mix %`: `DIVIDE([Net Sales], CALCULATE([Net Sales], REMOVEFILTERS(<dimension>)))` | Group net sales ÷ total net sales |
| K15 | Retained Stores | Active in both year Y and Y−1 (from 2024) | Same pattern: `[@cy] > 0 && [@py] > 0` | `count(*) FILTER (WHERE cy > 0 AND py > 0)`; 2025: 2,052 |
| K16 | New Stores Net Sales | Net sales of the stores counted in K09 (sales impact of acquisition) | `SUMX(FILTER(_stores, [@cy] > 0 && NOT([@py] > 0)), [@cy])` | `sum(cy) FILTER (WHERE cy > 0 AND coalesce(py,0) <= 0)`; 2025: $8,430,281.05 |
| K17 | Lost Stores PY Net Sales | Prior-year net sales of the stores counted in K10 (sales at risk from churn) | `SUMX(FILTER(_stores, NOT([@cy] > 0) && [@py] > 0), [@py])` | `sum(py) FILTER (WHERE coalesce(cy,0) <= 0 AND py > 0)`; 2025: $4,884,536.35 |
| K18 | Sales Lines | Number of invoice lines (activity volume; includes return lines) | `COUNTROWS(fact_sales)` | `count(*)`; 2025: 2,490,613 |

## Time intelligence (applied to K04, K05, K07, K08)

| ID | Variant | DAX pattern (measure names: `<Measure> PY`, `YoY %`, `PM`, `MoM %`, `YTD`, `PY YTD`, `YTD vs PY %`) |
|---|---|---|
| T01 | Prior Year (PY) | `CALCULATE([Measure], SAMEPERIODLASTYEAR(dim_date[date]))` |
| T02 | YoY % | `DIVIDE([Measure] - [Measure PY], [Measure PY])`, blank when either value is blank |
| T03 | Prior Month / MoM % | `CALCULATE([Measure], DATEADD(dim_date[date], -1, MONTH))`; use at month level |
| T04 | YTD / YTD vs PY YTD | `CALCULATE([Measure], DATESYTD(dim_date[date]))` vs `CALCULATE([Measure], SAMEPERIODLASTYEAR(DATESYTD(dim_date[date])))`; `YTD vs PY %` = change between the two |

## Data quality KPIs (Data Quality page)

| ID | KPI | Definition |
|---|---|---|
| Q01 | Duplicate rows removed | Published rows − deduplicated rows (554,076 in Sep–Dec 2025) |
| Q02 | Duplicate value removed | Sales value of removed duplicates (≈ $95.9 M) |
| Q03 | Rows by invoice-ID era | Line-level IDs (to Aug 2025) vs invoice-level IDs (from Sep 2025) |
| Q04 | Recomputed liters | Rows whose published liters differ from bottles × ml (Nov–Dec 2025) |

## Deliberately excluded: gross margin

Gross margin is **not** reported. Reasons (decision D-C02-07):

1. **Coverage:** state bottle cost is published only from July 2025; January 2023 – June 2025 has no cost, so there is no year-over-year comparison.
2. **It is regulated, not managed:** Iowa Code §123.24 sets the price as the wholesale cost plus a markup of up to 50 %. The observed margin is a flat ~33.3 % (Jul–Oct 2025: 33.2–33.5 %), so it does not explain performance or support decisions.
3. **Risk of a misleading signal:** in Nov–Dec 2025 sales exceed bottles × list price (likely additional charges, such as split-case charges allowed by the same section), which would show as a false +2.6 pp "margin improvement".
4. **Estimation was tested and rejected:** an item-level markup estimate back-tested on Oct–Dec 2025 had ~0.2 pp error in a normal month and ~1.8 pp by category, but it only restates the regulatory rule; it adds precision, not information.
