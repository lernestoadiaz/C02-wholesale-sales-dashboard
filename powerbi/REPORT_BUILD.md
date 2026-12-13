# Report build guide (Power BI project)

> The report is stored as code: a Power BI project (`wholesale_sales_dashboard.pbip`) with the semantic model in `wholesale_sales_dashboard.SemanticModel/` (TMDL) and the pages in `wholesale_sales_dashboard.Report/` (PBIR, one JSON file per page and visual). Layout and interactions follow `reports/dashboard_design.md` v1.1. All visible text in English.

## 1. Open the report

1. Build the data: `python src/build_model.py` (writes `data/processed/model/*.parquet`).
2. Open `wholesale_sales_dashboard.pbip` in Power BI Desktop (recent version; PBIR and `.pbip` support on).
3. *Transform data → Edit parameters → DataFolder*: absolute path of `data/processed/model` on your computer, without a trailing backslash. Then **Refresh** (about 7.7 M fact rows).
4. *File → Options → Current file → Regional settings*: **English (United States)**, so dates read "Jan 2025".

`model.tmdl` and `report_support.tmdl` are the readable sources of the model: KPIs in `model.tmdl`; report-only objects (metric switch, Pareto axis, county list, titles, drill-through headers) in `report_support.tmdl`. To rebuild the model in a blank report, apply both scripts in **TMDL view**, in that order, and refresh.

## 2. Pages

| Page | Content |
|---|---|
| Executive Overview | 6 KPI cards with YoY; monthly trend CY vs PY (columns, metric switch, tooltip page); YTD vs prior year; net sales by family; top 10 chains |
| Products and Mix | Family → category → item matrix; top 20 vendors (K13); premiumization scatter; mix by family CY vs PY |
| Customers and Regions | Top 15 counties; store lifecycle (K09–K10) and sales impact; chain vs independent 2023–2025; store Pareto (K12); store table |
| Store Detail | Drill-through from a store, chain or county; header, KPIs, monthly trend, mix by family, top 10 items |
| Item Detail | Drill-through from an item, category or family; header, KPIs, monthly trend, price per liter, top 10 stores |
| Data Quality | Published vs deduplicated rows (Q01–Q02), invoice-ID era (Q03), recomputed liters (Q04), note on the excluded margin |
| Month at a glance | Tooltip page (hidden): month, net sales, YoY, return rate, top 5 categories |

Interactions: Year / Family / Chain / County slicers synced on pages 1–5 (default 2025); **Reset** bookmark buttons on pages 1–3 (Ctrl + click in Desktop); metric switch on pages 1, 4 and 5.

## 3. Checks

With **Year = 2025** and no other filter (values from SQL on the same Parquet files):

| Measure | Filter | Expected |
|---|---|---|
| `Cumulative Store Share %` | `Store Percentile` = 10 | 59.1 % (equal to `Top 10% Store Share`) |
| `Cumulative Store Share %` | `Store Percentile` = 50 | 90.7 % |
| `Chain Stores Sales %` | — | 61.2 % (2024: 61.3 %) |
| `Bottles Sold PY` | — | 31,390,251 |
| `Category Mix % PY` | family = Whiskey | 32.3 % |
| `Category Mix Change (pp)` | family = Whiskey / Vodka | −0.3 pp / +0.3 pp |

Interaction checks: drill through from a store row and from an item in the matrix; hover a monthly column (tooltip page); switch the metric (columns, title and number format change); change a slicer and press Reset.

## 4. Notes

- **Tooltip page:** Power BI Desktop ignores a tooltip page when the visual stores `type: 'ReportPage'` explicitly; storing only `section` works. Line charts keep the default tooltip.
- **Metric switch:** the trend uses the `Selected Metric` / `Selected Metric PY` measures instead of a field parameter, so the tooltip page works on it.
- **No map:** a filled county map needs an Azure Maps sign-in; the report uses a top 15 counties bar instead.
- The `.pbix` (about 214 MB) goes to the GitHub Release, not the repository.
