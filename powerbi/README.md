# Power BI semantic model

`model.tmdl` is the source of the Power BI semantic model and `wholesale_sales_dashboard.pbip` the Power BI project with the report pages: 7 tables loaded from the Parquet files of `src/build_model.py`, 5 one-to-many relationships (single direction), `dim_date` marked as the date table, and 73 measures: 56 in `model.tmdl` (KPIs K01–K18, time intelligence T01–T04 and data-quality Q01–Q04 from `reports/kpi_catalog.md`) and 17 report-only measures in `report_support.tmdl` (titles, metric switch, chain and Pareto helpers). It is a TMDL script that Power BI Desktop applies in **TMDL view**.

## Build the .pbix

1. Build the data: `python src/build_model.py` (writes `data/processed/model/*.parquet`).
2. Open Power BI Desktop with a blank report. In *File > Options and settings > Options > Current file > Data load*, turn off **Auto date/time** (`dim_date` is the calendar).
3. Open `model.tmdl` in a text editor and replace the placeholder path of `DataFolder` (line 4) with the absolute path of `data/processed/model` on your computer, without a trailing backslash.
4. In **TMDL view**, open a new tab, paste the whole script and select **Apply**.
5. Select **Refresh** (Home ribbon). The model loads about 7.7 M fact rows.
6. Apply `report_support.tmdl` in **TMDL view** and refresh. The report pages are in the Power BI project `wholesale_sales_dashboard.pbip` (see `REPORT_BUILD.md`).
7. Save as `wholesale_sales_dashboard.pbix`. The file is distributed in the GitHub Release, not in the repository.

To change the data folder later: *Transform data > Edit parameters > DataFolder*.

## Check the measures

`python src/kpi_reference.py` recomputes the KPIs in SQL from the same Parquet files and writes `reports/kpi_reference_values.csv` (the Power BI filter and the expected value for each checkpoint) and `reports/kpi_reference_month_family.csv` (net sales, liters, bottles and lines by month and family). Each measure in Power BI must match its SQL value: identical counts, and amounts within $0.01.

## Notes

- `sales_usd` and `liters` are fixed decimals, so sums match SQL to the cent.
- New / Retained / Lost Stores follow the annual rule of `reports/data_model.md` §3: they need one year in the filter and start in 2024.
- `data_quality_month` is a disconnected table for the Data Quality page; the synced slicers do not filter it.
- Report-only objects (metric switch, Pareto axis, county names for the map, titles and drill-through headers) live in `report_support.tmdl`, separate from the KPIs in `model.tmdl`.
