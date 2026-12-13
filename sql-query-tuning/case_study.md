# Case Study: Four Query Fixes on a 7M-Row Orders Schema

**Engine:** PostgreSQL 16.15 (single node, parallelism and JIT off for stable timings)
**Data:** fully synthetic, generated with `generate_series()` and `random()` (seeded). 200k customers, 5k products, 2M orders, 5M order items. No real or client data.
**Method:** 1 warm-up run plus 5 timed runs per query, median of `EXPLAIN (ANALYZE, BUFFERS)` execution time. Result sets compared for equality where a query was rewritten.
**Honesty note:** measured on PostgreSQL, not SQL Server. A T-SQL equivalent is included, not benchmarked.

## Results

| # | Problem | Before | After | Fix |
|---|---------|--------|-------|-----|
| 1 | Customer order history, LIMIT 20 | 90.33 ms (Seq Scan, 14,709 pages) | 0.1 ms (22 pages) | Composite covering index `(customer_id, order_date DESC) INCLUDE (status, total_amount)` |
| 2 | Monthly revenue with `EXTRACT(YEAR/MONTH)` | 314.65 ms (stays 294 ms even with an index) | 7.76 ms (Index Only Scan, 171 pages) | Sargable date range plus `(order_date, order_id) INCLUDE (total_amount)`; identical result |
| 3 | Top 10 products for a month (join) | 1195 ms | 243 ms (about 4.9x) | Covering index on `order_items(order_id)` plus a planner cost setting (see below) |
| 4 | Deep pagination, OFFSET 1,500,000 | 1096.66 ms | 0.08 ms (4 pages) | Keyset pagination; identical 50 rows (md5 verified) |

## Lessons

1. **Indexes do not rescue non-sargable predicates.** Wrapping the column in a function (Q2) kept a full scan even with the right index. Rewriting the predicate as a range was the fix.
2. **Covering indexes remove table lookups.** `INCLUDE` columns made scans index-only (0 heap fetches).
3. **OFFSET cost grows with page depth.** Keyset pagination stays constant.
4. **A new index is not always used.** In Q3 the index existed but, at default settings, runtime was 1151 ms vs 1195 ms without it, because the planner chose a hash join with a full scan of 5M rows. The default `random_page_cost = 4` assumes spinning disks. At `1.1` (SSD-appropriate) the planner chose a nested loop with index-only lookups: 243 ms. Without the index, the same setting changed nothing (1238 ms). Both the index and a realistic cost model were needed. Verify the plan, do not assume.

## Files
`pg_setup.sql` (data), `run_benchmark.py` (harness), `tsql_equivalent.sql` (SQL Server version, unbenchmarked).
