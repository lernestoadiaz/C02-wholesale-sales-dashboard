# Data Model and Preparation Rules

> Status: **v1.1** — design C02-T07; implemented in `src/build_model.py` (C02-T09, run `python src/build_model.py` from the case root) and Power BI (C02-T10). Source: Iowa Liquor Sales 2023–2025 (CC BY 4.0). Profiling evidence: `notebooks/01_profile_iowa.ipynb` §8 (findings F1–F11).

## 1. Star schema

```
                 dim_date
                    │
 dim_store ── fact_sales ── dim_item
                 │     │
        dim_vendor     dim_category
```

All relationships are one-to-many from dimension to fact, single direction. `dim_date` is marked as the date table.

| Table | Grain | Key | Main columns |
|---|---|---|---|
| `fact_sales` | One invoice line (deduplicated) | `sales_line_id` (surrogate) | `date_key`, `store_key`, `item_key`, `vendor_key`, `category_key`, `invoice_id`, `invoice_id_era`, `bottles`, `sales_usd`, `liters`, `is_return` |
| `dim_date` | Day, 2023-01-01 – 2025-12-31 | `date_key` (yyyymmdd) | `date`, `year`, `quarter`, `month`, `month_name`, `year_month`, `month_start`, `day_of_week` (ISO 1–7), `day_name`, `is_weekend` |
| `dim_store` | Store (current attributes) | `store_key` | `store_no`, `store_name`, `chain`, `is_chain`, `address`, `city`, `zip_code`, `county_fips`, `county`, `first_purchase_date`, `last_purchase_date` |
| `dim_item` | Item (current attributes) | `item_key` | `item_no`, `item_description`, `pack`, `bottle_volume_ml` |
| `dim_vendor` | Vendor (current name) | `vendor_key` | `vendor_number`, `vendor_name` |
| `dim_category` | Category | `category_key` | `category_code`, `category_name`, `family` |

**History rule (D-C02-08):** dimensions keep the most recent attributes (SCD type 1). Vendor and category are stored on each fact line *as sold*, so the historical mix does not change when an item later moves to another vendor or category. Store renames (e.g. Kum & Go → Maverik) show under the current name.

## 2. Preparation rules (raw → model)

| ID | Rule | Reason (finding) |
|---|---|---|
| R01 | Read the raw zips untouched; stage one Parquet file per year, all columns as text (`src/stage_raw.py`) | Raw data is immutable |
| R02 | Remove exact duplicate rows (all published columns equal); keep one copy | F3: 554,076 duplicate copies in Sep–Dec 2025 |
| R03 | Cast types: dates, integers, decimals; all casts must succeed (else stop) | F11 |
| R04 | `sales_line_id` = row number ordered by date, invoice_id, store, item, and remaining columns (deterministic) | F2: invoice_id is not unique from Sep 2025 |
| R05 | `invoice_id_era` = `line-level` (to Aug 2025) or `invoice-level` (from Sep 2025), from the ID format | F2 |
| R06 | `liters` = bottles × bottle volume ml / 1000 (published liters ignored) | F6: liters rounded in Nov–Dec 2025 |
| R07 | `is_return` = bottles < 0; returns stay in the fact with negative values | F7 |
| R08 | `sales_usd` = published `sales_dollars` (revenue of record) | F5 |
| R09 | Text keys kept as published (`store_no` leading zeros are distinct stores) | F10 |
| R10 | Names trimmed (inner spaces collapsed) and upper-cased; current attributes = values on the latest line per key (latest date, then highest `sales_line_id`); category names unified per code | F10 |
| R11 | Store location from the latest line that has one; a store never located → `Unknown` (none in 2023–2025) | F9 |
| R12 | `chain` from `src/reference/chain_rules.csv` (ordered regex on current store name, first match); no match → `Independent` | Customer grouping (D-C02-08) |
| R13 | `family` from `src/reference/category_families.csv` (longest code prefix wins) | Executive grouping (D-C02-08) |
| R14 | Large lines are kept (max 13,200 bottles / $260,832); none removed as outliers | F8 |

Coverage measured in design (2023–2025): 20 chain rules match 1,351 of 2,462 stores and **61.4 %** of net sales; the rest are independent stores. 48 category codes map to **11 families** with no unmapped code.

## 3. Store lifecycle (K08–K10, annual)

For each store and year Y (2024, 2025): **Active** = net sales > 0 in Y. **New** = active in Y and not in Y−1. **Retained** = active in both. **Lost** = active in Y−1 and not in Y. 2023 has no prior year in scope, so New/Lost start in 2024.

## 4. Outputs

| Output | Use |
|---|---|
| `data/processed/model/*.parquet` | Power BI model: fact + 5 dimensions, plus `data_quality_month` (disconnected table for the Data Quality page, Q01–Q04) |
| `data/processed/looker/*.csv` (UTF-8, `snake_case`, ≤ 100 MB each) | Looker Studio sources (D-C02-05): `sales_by_region_month` (month × county × chain × family), `sales_by_product_month` (month × family × category × vendor × item), `store_lifecycle_year` (§3 flags), `data_quality_month` |
| `data/sample/sample_2025-12_*.csv` | One full month of the fact (Dec 2025) plus the dimension rows it uses, for GitHub (ESP-DATOS-02) |
| `data/processed/build_summary.json` | Row counts, totals and coverage of the last run |

Built-in checks stop the run on failure: casts without silent rounding (R03), every invoice ID classified (R05), unique keys and no fact row lost in joins, every category mapped to a family (R13), extract totals equal to the fact, CSV ≤ 100 MB with `snake_case` columns, sample ≤ 50 MB. Outputs are byte-identical across runs.
