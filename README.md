# Wholesale sales dashboard: Power BI + Looker Studio on 7.7 million invoice lines

**English** · [Español](README.es.md)

> An interactive sales dashboard for a liquor wholesaler, built on 7.7 million public invoice lines. A reproducible Python/SQL pipeline feeds a Power BI star-schema model and a public Looker Studio version, and every KPI is reconciled against SQL: 4,950 checks, zero failures.

![Executive Overview page in Power BI](assets/01_executive_overview.png)

*Portfolio project — scenario based on public data.*

## The problem
The commercial team of a liquor wholesaler selling to about 2,200 stores asked for "an interactive dashboard with the KPIs of the business, fed from my data, that my team can explore without help." The director needs one executive page; category and account managers need to find out which products, customers and regions explain growth or decline. The published data makes that hard: it changes grain midway through 2025, repeats whole rows, and carries figures that cannot be summed as delivered. The team needs numbers they can trust, comparisons against last year and last month, and a process they can rerun.

Questions the dashboard answers:

| | Question | Page |
|---|---|---|
| BQ1 | How do net sales and liters evolve vs last year, last month and year-to-date? | Executive Overview |
| BQ2 | Which categories, vendors and items drive or hold back growth? Is price per liter moving? | Products and Mix |
| BQ3 | How concentrated are sales by store, chain and county? How many stores are active, new or lost? | Customers and Regions |
| BQ4 | What is the return rate and where does it concentrate? | Customers and Regions, Products and Mix |
| BQ5 | What was corrected in the data, and how much does it change the result? | Data Quality |

## The result
- **A 7-page Power BI report** (executive view, products, customers, store and item detail, data quality, tooltip page) on a star schema with 73 DAX measures, time intelligence (YoY, MoM, YTD, YTD vs prior year) and advanced interactivity: drill-through, page tooltip, reset bookmarks and synced filters.
- **A public Looker Studio version** with the main KPIs, no sign-in needed: [open the report](https://datastudio.google.com/reporting/26ba5834-7463-4fd9-92c5-b841ce4e52e8).
- **One command rebuilds everything**: 8,275,221 published rows → 7,721,145 model rows, 7 model tables and 4 Looker extracts in one to two minutes.
- **Every KPI reconciled to SQL**: 4,950 checks in five layers, all passing. Power BI matches SQL on 1,584 month × family combinations to the cent, and the public Looker report matches Power BI on 15 headline values.
- **A KPI catalog** of 18 core KPIs, 4 time-intelligence patterns and 4 data-quality KPIs, each with business definition, DAX formula and SQL equivalent ([catalog](reports/kpi_catalog.md)).

### Interactions
Drill-through from a store row to its own page, and a page tooltip on the monthly trend:

![Drill-through from the Stores table to Store Detail](assets/07_drillthrough_store_detail.gif)

![Page tooltip on the monthly net sales chart](assets/08_tooltip_month.gif)

## Key findings (2025 vs 2024)
1. **Sales fell 5.0 %, and it is a volume story.** Net sales went from $447.2 M to $424.8 M (−$22.4 M). Liters dropped 4.8 %, while price per liter stayed flat at $19.15 (−0.2 %), so there is no sign of customers trading down.
2. **The two largest vendors moved in opposite directions.** Diageo Americas (20.3 % of net sales) fell 8.8 %, while Sazerac (17.7 %) grew 7.8 %. The top 20 vendors account for 90.9 % of sales, so a few accounts explain most of the movement.
3. **More stores, smaller baskets.** Active stores rose 3.8 % (2,161 → 2,243): 191 new stores brought $8.4 M, and 109 lost stores had bought $4.9 M the year before. Net sales per active store still dropped from $207 K to $189 K (−8.5 %).
4. **Sales depend on a small share of stores.** The top 10 % of stores generate 59.1 % of net sales (58.1 % in 2024); chains account for 61.2 % of sales, with Hy-Vee alone at 30.3 %.
5. **The raw data would have misled anyone using it as delivered.** 554,076 duplicate rows (about $95.9 M, 6.7 % of published rows) appear between September and December 2025; without removing them, Q4 2025 looks roughly twice as large. The Data Quality page shows what was corrected and how much.

![Customers and Regions page](assets/03_customers_and_regions.png)

## Why gross margin is not shown
It was considered and left out on purpose, with evidence ([decision D-C02-07](reports/kpi_catalog.md#deliberately-excluded-gross-margin)):

1. **No year-over-year comparison is possible.** The source publishes the state bottle cost only from July 2025; January 2023 – June 2025 has none.
2. **It is regulated, not managed.** Iowa Code §123.24 sets the price as wholesale cost plus a markup of up to 50 %. The observed margin is a flat ~33.3 % (July–October 2025: 33.2–33.5 %), so it would not explain performance or support decisions.
3. **It would send a false signal.** In November–December 2025, sales exceed bottles × list price (likely additional charges such as split-case fees), which would show as a false +2.6 percentage-point "margin improvement".
4. **Estimating it was tested and rejected.** An item-level markup estimate back-tested on October–December 2025 had about 0.2 pp of error in a normal month and 1.8 pp by category, but it only restates the regulatory rule.

---

## Data
| | |
|---|---|
| Source | [Iowa Liquor Sales](https://data.iowa.gov/d/m3tr-qhgy) — Iowa Department of Revenue, Alcohol Operations Bureau (data.iowa.gov) |
| License | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Period / downloaded | January 2023 – December 2025 (3 full years), downloaded 2026-12-09 |
| Size | 8,275,221 published rows · 1.76 GB in 3 annual zip files · 7,721,145 rows after removing exact duplicates |

The raw files are far larger than GitHub allows, so they are not in the repository. Download the three annual files (`iowa_liquor_sales_2023_1260_rows.zip`, `..._2024_1261_...`, `..._2025_1262_...`) from data.iowa.gov into `data/raw/2026-12_iowa-liquor-sales/`. A sample is in `data/sample/`: one full month (December 2025) of the fact table and the dimension rows it uses.

The data is public and was transformed for this project (deduplication, recomputed liters, chain classification); it is not an official product of the State of Iowa. Scenario: a fictional wholesaler team built on public data — no real company or client is represented.

## Process
1. **Diagnosis** — profiled the source with SQL ([notebook](notebooks/01_profile_iowa.ipynb)): 11 findings, among them duplicated rows, a change of invoice grain in September 2025, liters rounded to whole numbers in November–December 2025, 9,061 return lines and empty cost fields before July 2025.
2. **Design** — scenario, audience and business questions; a KPI catalog; a star schema (one fact table and five dimensions, including the calendar) with 14 documented preparation rules ([data model](reports/data_model.md)); page wireframes and interactions ([dashboard design](reports/dashboard_design.md)).
3. **Build** — one command runs the pipeline: DuckDB for staging, deduplication and the star schema over millions of rows, pandas for fine-grained cleaning, Parquet outputs, and aggregated CSV extracts for Looker Studio. Power BI model and report are versioned as a project (`.pbip`) with TMDL measures.
4. **Validation** — KPIs recomputed independently in SQL and compared with Power BI and Looker in five layers ([reconciliation report](reports/kpi_reconciliation.md)); a from-scratch rebuild on a clean copy gives identical table contents; every Power BI visual renders in under 0.4 s in Performance Analyzer (slowest: 377 ms against a 2 s limit); acceptance criteria checked one by one ([acceptance check](reports/acceptance_check.md)).

## The two versions
| | Power BI | Looker Studio |
|---|---|---|
| Pages | 7 (including drill-through and tooltip pages) | 3: Overview, Products, Customers and Regions |
| Data | Full star schema, 7.7 M fact rows | Aggregated extracts (month × county × chain × family, and others) to respect the tool's limits |
| Access | `.pbix` in the [GitHub Release](https://github.com/lernestoadiaz/C02-wholesale-sales-dashboard/releases/tag/v1.0.0) (no free public link) | [Public link](https://datastudio.google.com/reporting/26ba5834-7463-4fd9-92c5-b841ce4e52e8), no sign-in |

Looker Studio shows compact numbers by design (for example $424.8M), and formats numbers and dates by the viewer's locale. Seven of the 15 headline values match Power BI within that display rounding rather than to 0.01 %; the underlying extracts match SQL exactly.

| Products and Mix (Power BI) | Overview (Looker Studio) |
|---|---|
| ![Products and Mix](assets/02_products_and_mix.png) | ![Looker Studio overview](assets/09_looker_overview.png) |

More screenshots are in [`assets/`](assets/): Store Detail, Data Quality and the other Looker Studio pages.

## Tools
Python · DuckDB (SQL) · pandas · PyArrow (Parquet) · Power BI (DAX, TMDL, `.pbip`) · Looker Studio · Jupyter

## Project structure
```
data/
  raw/         original zip files (never modified; not in the repo)
  processed/   model tables (Parquet) and Looker extracts (CSV)
  sample/      one month of the fact table + dimensions, as CSV
notebooks/     profiling of the source
src/           staging, model build, SQL reference values, reconciliation
  reference/   chain rules and category-to-family mapping
powerbi/       semantic model (TMDL), report project (.pbip), theme
looker/        Looker Studio build guide
reports/       KPI catalog, data model, design, reconciliation, acceptance check
assets/        screenshots and GIFs
```

## How to run
```bash
git clone https://github.com/lernestoadiaz/C02-wholesale-sales-dashboard.git
cd C02-wholesale-sales-dashboard
python -m venv .venv
# Windows: .venv\Scripts\activate   ·   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# put the 3 annual zip files in data/raw/2026-12_iowa-liquor-sales/
python src/check_env.py              # checks Python, packages and raw files
python src/build_model.py            # stages the zips, builds the model and Looker extracts (about 1-2 min)
python src/kpi_reference.py          # SQL reference values for every KPI checkpoint
python src/reconcile_kpis.py compare # reconciliation report (runs the layers that have their input; Power BI layers need the exports described in the script header)
```
Outputs: `data/processed/model/*.parquet` and `data/processed/looker/*.csv`. Use `python src/build_model.py --restage` to rebuild the staging from the zips. Requires Python 3.12 or newer.

**Power BI:** open `powerbi/wholesale_sales_dashboard.pbip` in Power BI Desktop, then set the `DataFolder` parameter (*Transform data > Edit parameters*) to the absolute path of `data/processed/model`. To rebuild the model from the TMDL scripts, follow [`powerbi/README.md`](powerbi/README.md). Alternatively, download `wholesale_sales_dashboard.pbix` from the GitHub Release.

## License
Code: [MIT](LICENSE). Data: see the source license in [Data](#data); derived data keep those terms.

## About
Luis Acosta — Data & BI Analyst.
