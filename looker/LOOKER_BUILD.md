# Report build guide (Looker Studio)

> Public version of the dashboard: three pages with the main KPIs (`reports/dashboard_design.md`, "Looker Studio version"), built on the aggregated CSVs from the pipeline (`reports/data_model.md` §4, decision D-C02-05). Looker Studio has no report-as-code format, so this guide is the source of the build. All visible text in English.
> Drill-through, tooltip pages, bookmarks and the metric switch are Power BI only (`powerbi/REPORT_BUILD.md`).

## 1. Data sources

Build the data first: `python src/build_model.py` writes `data/processed/looker/*.csv` (UTF-8, `snake_case`, each ≤ 100 MB).

In Looker Studio: *Create → Data source → File Upload → Create dataset*, add the file, select that dataset and *Connect*; one dataset and one data source per file (a dataset only appends files with identical headers). Name them as below.

| Data source | File | Grain | Used on |
|---|---|---|---|
| `C02 Region` | `sales_by_region_month.csv` | month × county × chain × family | Overview, Customers and Regions |
| `C02 Product` | `sales_by_product_month.csv` | month × family × category × vendor × item | Products |
| `C02 Lifecycle` | `store_lifecycle_year.csv` | store × year | Overview (Active Stores), Customers and Regions |
| `C02 Data Quality` | `data_quality_month.csv` | month | Overview (data quality note) |

### 1.1 Field types (set before *Create report*)

| Field | Type | Default aggregation | Why |
|---|---|---|---|
| `month_start` | Text | None | Looker Studio may refuse the direct conversion to Date; use the calculated `month_date` (§1.2) |
| `year` | Number | None | Not summed |
| `store_no`, `item_no` | Text | None | Keeps leading zeros (`010003`) |
| `county`, `chain`, `family`, `category_name`, `vendor_name`, `item_description`, `store_name`, `status` | Text | None | |
| `gross_sales_usd`, `returns_usd`, `net_sales_usd`, `duplicate_sales_usd_removed`, `published_sales_usd`, `model_sales_usd` | Currency (USD) | Sum | |
| `liters`, `bottles`, `lines`, `*_rows`, `is_active`, `is_new`, `is_retained`, `is_lost` | Number | Sum | |

Empty `gross_sales_usd` cells (groups with returns only) load as null; `SUM` ignores them, as in SQL.

### 1.2 Calculated fields

Add them in each data source (*Add a field*), so every chart uses the same definition. KPI IDs refer to `reports/kpi_catalog.md`.

| Data source | Field | Formula | Type | KPI |
|---|---|---|---|---|
| Region, Product | `month_date` | `PARSE_DATE("%Y-%m-%d", month_start)` | Date | — |
| Region, Product | `Net Sales` | `SUM(net_sales_usd)` | Currency (USD) | K04 |
| Region, Product | `Liters Sold` | `SUM(liters)` | Number | K05 |
| Region, Product | `Bottles Sold` | `SUM(bottles)` | Number | K06 |
| Region, Product | `Price per Liter` | `SUM(net_sales_usd) / SUM(liters)` | Currency (USD) | K07 |
| Region, Product | `Return Rate` | `SUM(returns_usd) / SUM(gross_sales_usd)`; if `gross_sales_usd` loads as Text: `SUM(returns_usd) / (SUM(net_sales_usd) + SUM(returns_usd))` (same value) | Percent | K03 |
| Region | `Channel` | `CASE WHEN chain = "Independent" THEN "Independent" ELSE "Chain" END` | Text | K14 |
| Lifecycle | `year_start` | `PARSE_DATE("%Y%m%d", CONCAT(CAST(year AS TEXT), "0101"))` (`DATE(year, 1, 1)` fails at run time) | Date | — |
| Lifecycle | `Store #` | `CASE WHEN LENGTH(store_no) = 5 THEN CONCAT("0", store_no) ELSE store_no END` (the upload reads `store_no` as a number and drops the leading zero of the 585 six-digit IDs; changing the type afterwards does not restore it) | Text | — |
| Lifecycle | `Active Stores` | `SUM(is_active)` | Number | K08 |
| Lifecycle | `New Stores` | `SUM(is_new)` | Number | K09 |
| Lifecycle | `Lost Stores` | `SUM(is_lost)` | Number | K10 |
| Lifecycle | `Retained Stores` | `SUM(is_retained)` | Number | — |
| Data Quality | `Duplicate Rows Removed` | `SUM(duplicate_rows_removed)` | Number | Q01 |
| Data Quality | `Duplicate Sales Removed` | `SUM(duplicate_sales_usd_removed)` | Currency (USD) | Q02 |

In every chart, set *Date range dimension* = `month_date` (Region, Product) or `year_start` (Lifecycle), so the report date control filters it. `C02 Data Quality` has no date field, so its note always shows 2023–2025.

### 1.3 Field IDs across data sources

A filter control only filters charts from another data source when the field **ID** (not just the name) matches. In the report: *Resource → Manage field names and IDs* and give the same ID to:
- `chain` and `county` in `C02 Region` and `C02 Lifecycle`;
- `family` in `C02 Region` and `C02 Product`.

Check C in §4 confirms it works.

## 2. Report setup

- Name: **C02 Wholesale Sales Dashboard — Portfolio project (public data)**.
- *Theme and layout*: canvas 1366 × 900; font Roboto; page background `#f9f9f9`, chart background `#ffffff`, border `#e7e7e7` radius 4; chart palette in order `#257de0`, `#f47230`, `#00b894`, `#f2a600`, `#ee7fac`, `#008a17`, `#6a4ce2`, `#ec4647` (same as `powerbi/theme.json`); positive change `#006c10`, negative `#dc3c3d`.
- Header on every page (report-level component): title, **Date range** control (default *Custom* 2025-01-01 → 2025-12-31), and page navigation.
- Every scorecard and chart that shows change: *Comparison date range → Previous year*.
- Footer on every page: "Source: Iowa Department of Revenue, Iowa Liquor Sales (data.iowa.gov, CC BY 4.0). Portfolio project — scenario based on public data. Gross margin is not reported (see README)."

## 3. Pages

### 3.1 Overview (BQ1)
Controls: Family, Chain, County (drop-downs on `C02 Region`).

| Component | Data source | Setup |
|---|---|---|
| 4 scorecards | Region | `Net Sales`, `Liters Sold`, `Price per Liter`, `Return Rate`; comparison previous year, show change as %; for `Return Rate`, *reverse colors* (lower is better) |
| Scorecard | Lifecycle | `Active Stores`, comparison previous year; subtitle "Not filtered by family" |
| Time series chart | Region | Dimension `month_date` (Year Month), metric `Net Sales`, comparison previous year, both series as bars, Y axis from 0 (the column chart has no comparison option); title "Net sales by month, current vs prior year" |
| Table with bars | Region | Dimension `family`, metric `Net Sales` (bar), comparison previous year, 11 rows |
| Table | Region | Dimension `chain`, metrics `Net Sales`, `Net Sales` as *Percent of total*, change vs previous year; top 10 rows |
| Data quality note | Data Quality | Text + two scorecards (the source has no date field, so they always show 2023–2025): `Duplicate Rows Removed`, `Duplicate Sales Removed`; text "Exact duplicates published in Sep–Dec 2025 were removed before any KPI. Details: GitHub README." with the link to the repo |

### 3.2 Products (BQ2, BQ4)
Controls: Family, Category (`category_name`), Vendor (`vendor_name`) on `C02 Product`. Chain and County do not apply (the product extract has no store attributes); say so in a subtitle.

| Component | Data source | Setup |
|---|---|---|
| Table with bars | Product | Dimensions `family`, `category_name`; metrics `Net Sales` (bar), change vs previous year, `Liters Sold`, `Price per Liter`, `Return Rate`; sorted by `Net Sales` desc |
| Bar chart | Product | Dimension `vendor_name`, metric `Net Sales`, top 20; title "Top 20 vendors" |
| Scatter | Product | Dimension `category_name`; X `Liters Sold`, Y `Price per Liter`, bubble size `Net Sales`; title "Premiumization: price per liter vs volume by category" |
| Table | Product | Dimension `family`, metric `Net Sales` as *Percent of total* ("Share"), comparison previous year shown as absolute change (points); title "Mix by family: share and change vs prior year" |

### 3.3 Customers and Regions (BQ3, BQ4)
Controls: Chain, County, Family (on `C02 Region`; Family does not filter `C02 Lifecycle`).

| Component | Data source | Setup |
|---|---|---|
| Table with bars | Region | Dimension `county`, metric `Net Sales` (bar), comparison previous year (bar charts have no comparison), 15 rows |
| Donut | Region | Dimension `Channel`, metric `Net Sales` |
| 3 scorecards | Lifecycle | `New Stores`, `Lost Stores`, `Retained Stores` (comparison previous year); note "New / lost vs the previous year; first year 2023 has no comparison" |
| Table | Lifecycle | Dimensions `Store #`, `store_name`, `chain`, `county`, `status`; metric `SUM(net_sales_usd)` labeled "Net Sales"; sorted desc, 20 rows per page; title "Stores" |

## 4. Checks

Values computed from the same CSVs (Python, Decimal); they match `reports/kpi_reference_values.csv`. Formal reconciliation vs Power BI: task C02-T13.

| ID | Filter | Component | Expected |
|---|---|---|---|
| A | Date 2025 | Net Sales / change | $424,814,286.01 / −5.01 % (PY $447,235,413.62) |
| A | Date 2025 | Liters Sold / change | 22,188,069.2 / −4.81 % |
| A | Date 2025 | Price per Liter / change | $19.15 / −0.22 % (PY $19.19) |
| A | Date 2025 | Return Rate | 0.0824 % (PY 0.0995 %) |
| A | Date 2025 | Active Stores / change | 2,243 / +3.79 % (PY 2,161) |
| B | Date 2025 | Net sales, Dec 2025 column | $41,657,070.00 (PY $41,196,967.68) |
| C | 2025, Family = Vodka | Net Sales on Overview and Products | $91,185,254.21 on both pages (field IDs aligned) |
| C | 2025, County = POLK | Net Sales / Active Stores | $97,469,772.36 / 310 (PY 293) |
| C | 2025, Chain = Hy-Vee | Net Sales / Active Stores | $128,866,883.66 / 192 (PY 196) |
| D | Date 2025 | New / Lost / Retained Stores | 191 / 109 / 2,052 |
| D | Date 2025 | Top family / county / vendor | Whiskey $135,813,023.56 · POLK · DIAGEO AMERICAS $86,283,029.62 |
| E | — | Duplicate rows / sales removed | 554,076 / $95.88 M |

## 5. Share

1. *Share → Manage access*: **Anyone on the internet can view** (or *Anyone with the link*). Uploaded files use the owner's credentials, so viewers need no access to the data sources.
2. *File → Report settings*: optional *Disable downloading, printing and copying for viewers*.
3. Open the link in a private (incognito) window, signed out: the three pages load and the controls work.
4. Copy the link for the README (C02-T16). Published report: https://datastudio.google.com/reporting/26ba5834-7463-4fd9-92c5-b841ce4e52e8

To refresh after re-running the pipeline: in each data source, *Edit connection*, upload the new file and remove the old one (file upload limits: 100 MB per file, 2 GB per user).
