# Dashboard Design — Pages and Interactions

> Status: **design v1.1** (task C02-T11; v1.0 from C02-T08, changes in `planeacion/C02/bitacora.md` D-C02-10). Audience: commercial director (Executive) and category / account managers (detail pages). KPI IDs refer to `kpi_catalog.md`; tables to `data_model.md`. All visible text in English.

## Global behavior

- **Synced slicers** on every page: Year, Family, Chain, County (Data Quality page excluded).
- **Default period:** 2025, compared with 2024 (PY).
- **Metric switch:** Net Sales / Liters / Bottles on the monthly trend, through the `Selected Metric` / `Selected Metric PY` measures (dynamic format). A field parameter was replaced so the tooltip page works on the trend.
- **Bookmarks:** "Reset" on Executive Overview, Products and Customers (drill-through pages keep their context; Data Quality has no slicers).
- **Tooltip page** "Month at a glance": on the monthly trend columns (also on the family bars) → Net Sales, YoY %, top 5 categories, return rate.
- **Drill-through:** Store Detail (from any store, chain or county visual) and Item Detail (from any item or category visual).

## Power BI pages

### 1. Executive Overview (BQ1)
```
┌──────────────────────────────────────────────────────────────────────┐
│ [Year] [Family] [Chain] [County]                         [Reset]     │
├──────────┬──────────┬──────────┬──────────┬──────────┬──────────────┤
│Net Sales │ YoY %    │ Liters   │ Price/L  │ Active   │ Return rate  │
│ K04      │ T02      │ K05+T02  │ K07+T02  │ stores K08│ K03         │
├──────────┴──────────┴──────────┴──────────┴──────────┴──────────────┤
│ Monthly trend CY vs PY, columns (metric switch, tooltip)│ YTD vs PY   │
├────────────────────────────────────────────────────────┴─────────────┤
│ Net Sales and YoY % by Family (bar)  │ Top chains: share and YoY     │
└──────────────────────────────────────┴───────────────────────────────┘
```

### 2. Products and Mix (BQ2, BQ4)
- Matrix Family → Category → Item: Net Sales, YoY %, Liters, Price/L, Return rate (drill-through to Item Detail).
- Vendor ranking with Top-20 Vendor Share (K13) and YoY.
- Scatter by category: Price/L change vs volume growth (premiumization).
- Mix % by family, CY vs PY (K14).

### 3. Customers and Regions (BQ3, BQ4)
- Top 15 counties by Net Sales (bar, YoY % in the tooltip); a filled map needs an Azure Maps sign-in.
- Chain bar chart: share and YoY; Independent vs chain split.
- Store lifecycle 2024 and 2025: New / Retained / Lost counts and sales impact (K09–K10).
- Concentration: Pareto curve of stores; Top-10 % Store Share (K12); Net Sales per Active Store (K11).
- Store table (drill-through to Store Detail).

### 4. Store Detail (drill-through)
Store header (chain, city, county, first/last purchase) · KPI cards · monthly trend CY vs PY · mix by family · top 10 items · returns.

### 5. Item Detail (drill-through)
Item header (category as sold, vendor, size) · monthly trend · top stores · price per liter over time.

### 6. Data Quality (BQ5)
Published vs deduplicated rows and value (Q01–Q02) · duplicates by month · invoice-ID era (Q03) · recomputed liters (Q04) · note on the excluded gross margin (`kpi_catalog.md`).

## Looker Studio version (public link)

Three pages with the main KPIs, fed by the aggregated CSVs (`data_model.md` §4): **Overview** (K04, K05, K07, K03 with YoY and monthly trend), **Products** (family / category / vendor), **Customers and Regions** (county, chain, store lifecycle). A short Data Quality note links to the GitHub README. Drill-through, tooltip pages and the metric switch are Power BI only.
