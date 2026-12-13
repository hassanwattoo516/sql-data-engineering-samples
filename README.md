# SQL and Data Engineering Samples

Two small, self-contained projects that show how I work with messy data and slow queries. All data is synthetic (seeded), so nothing here is real or client data.

## 1. `etl-pipeline/` : messy CSV to clean, validated PostgreSQL

Python (pandas) pipeline that generates 204,000 deliberately dirty order rows, then cleans, validates and loads them.

| Step | Result |
|------|--------|
| Rows in | 204,000 |
| Duplicates removed (by `order_id`) | 4,000 |
| Rejected, with a reason per row | 8,371 (bad date 3,000, bad amount 2,489, negative amount 1,200, missing qty 1,800) |
| Loaded into `orders_clean` | 191,629 |
| Reconciliation | counts match the database exactly (`rows_in - duplicates = loaded + rejected`) |
| Runtime | 1.7 seconds |

What it does: strips and lower-cases emails, maps country spellings (`pakistan `, `U.K.`, `usa`) to one standard value, parses dates strictly, writes rejected rows to an `orders_rejects` table instead of dropping them silently, loads with `COPY`, and verifies counts in the database. `analysis.py` then builds a sales report from the clean table (revenue by month and by country, results in `analysis.json`).

Run: `python etl_pipeline.py` (needs PostgreSQL; set `PGHOST`, `PGPORT`, `PGUSER`, `PGDATABASE`).

## 2. `sql-query-tuning/` : four slow queries fixed, with measured results

A case study on a 7M-row synthetic orders schema (PostgreSQL 16, median of 5 timed `EXPLAIN (ANALYZE, BUFFERS)` runs).

| Problem | Before | After |
|---------|--------|-------|
| Customer order history | 90.33 ms | 0.1 ms |
| Monthly revenue (non-sargable `EXTRACT`) | 314.65 ms | 7.76 ms |
| Top 10 products for a month | 1195 ms | 243 ms |
| Deep pagination (OFFSET 1,500,000) | 1096.66 ms | 0.08 ms |

Full write-up, lessons and the benchmark harness are in `sql-query-tuning/case_study.md`. Timings were measured on PostgreSQL, not SQL Server; a T-SQL equivalent is included but not benchmarked.

## About

Data engineer working with SQL Server, PostgreSQL, Azure Data Factory, Azure Data Explorer (KQL) and Python.
