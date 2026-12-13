#!/usr/bin/env python3
"""Benchmark slow vs optimized queries on the synthetic dataset (PostgreSQL 16).
Each query: 1 warm-up run, then 5 timed runs, median reported (EXPLAIN ANALYZE execution time)."""
import json, statistics, subprocess, sys

PSQL = ["psql", "-h", "/tmp", "-p", "5433", "-U", "postgres", "-d", "perfdemo", "-X", "-q", "-t", "-A"]
SETTINGS = "SET max_parallel_workers_per_gather = 0; SET jit = off;"


def sql(stmt):
    subprocess.run(PSQL + ["-c", stmt], check=True, capture_output=True, text=True)


def explain(stmt):
    out = subprocess.run(PSQL + ["-c", SETTINGS + " EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + stmt],
                         check=True, capture_output=True, text=True).stdout
    # psql prints SET command tags before the JSON; take the JSON line(s)
    start = out.index("[")
    return json.loads(out[start:])[0]


def node_types(plan, acc=None):
    acc = [] if acc is None else acc
    acc.append(plan["Node Type"])
    for p in plan.get("Plans", []):
        node_types(p, acc)
    return acc


def bench(label, stmt, runs=5):
    explain(stmt)  # warm-up
    times, last = [], None
    for _ in range(runs):
        last = explain(stmt)
        times.append(last["Execution Time"])
    plan = last["Plan"]
    bufs = plan.get("Shared Hit Blocks", 0) + plan.get("Shared Read Blocks", 0)
    return {"label": label, "median_ms": round(statistics.median(times), 2),
            "min_ms": round(min(times), 2), "max_ms": round(max(times), 2),
            "buffers_8kb_pages": bufs, "plan_nodes": node_types(plan)}


CUST = 123456
Q = {
 "Q1 customer order history": f"SELECT order_id, order_date, status, total_amount FROM orders WHERE customer_id = {CUST} ORDER BY order_date DESC LIMIT 20",
 "Q2 monthly revenue (function on column)": "SELECT count(*), sum(total_amount) FROM orders WHERE EXTRACT(YEAR FROM order_date) = 2025 AND EXTRACT(MONTH FROM order_date) = 3",
 "Q2 monthly revenue (sargable range)": "SELECT count(*), sum(total_amount) FROM orders WHERE order_date >= DATE '2025-03-01' AND order_date < DATE '2025-04-01'",
 "Q3 top products, one month": "SELECT oi.product_id, sum(oi.quantity * oi.unit_price) AS revenue FROM orders o JOIN order_items oi ON oi.order_id = o.order_id WHERE o.order_date >= DATE '2026-10-01' AND o.order_date < DATE '2026-11-01' GROUP BY oi.product_id ORDER BY revenue DESC LIMIT 10",
 "Q4 deep page (OFFSET)": "SELECT order_id, order_date, total_amount FROM orders ORDER BY order_date, order_id OFFSET 1500000 LIMIT 50",
 "Q4 deep page (keyset)": None,  # filled after we read the boundary row
}

results = {"engine": "PostgreSQL 16.15", "settings": "parallel workers off, JIT off, 5 timed runs after 1 warm-up, median", "rows": {}}

# ---- Stage 0: baseline (primary keys only) ----
for name in ["Q1 customer order history", "Q2 monthly revenue (function on column)",
             "Q3 top products, one month", "Q4 deep page (OFFSET)"]:
    results["rows"].setdefault(name, {})["before"] = bench(name, Q[name])
    print("before", name, results["rows"][name]["before"]["median_ms"], "ms", file=sys.stderr)

# ---- Stage 1: add indexes ----
sql("DROP INDEX IF EXISTS ix_orders_cust_date, ix_orders_date_id, ix_items_order")
sql("CREATE INDEX ix_orders_cust_date ON orders (customer_id, order_date DESC) INCLUDE (status, total_amount)")
sql("CREATE INDEX ix_orders_date_id ON orders (order_date, order_id) INCLUDE (total_amount)")
sql("CREATE INDEX ix_items_order ON order_items (order_id) INCLUDE (product_id, quantity, unit_price)")
sql("ANALYZE")

# boundary row for keyset pagination (same page as OFFSET 1500000)
b = subprocess.run(PSQL + ["-F", "|", "-c",
    "SELECT order_date, order_id FROM orders ORDER BY order_date, order_id OFFSET 1499999 LIMIT 1"],
    check=True, capture_output=True, text=True).stdout.strip().split("|")
Q["Q4 deep page (keyset)"] = (f"SELECT order_id, order_date, total_amount FROM orders "
    f"WHERE (order_date, order_id) > (DATE '{b[0]}', {b[1]}) ORDER BY order_date, order_id LIMIT 50")

after_map = {
 "Q1 customer order history": "Q1 customer order history",
 "Q2 monthly revenue (function on column)": "Q2 monthly revenue (sargable range)",
 "Q3 top products, one month": "Q3 top products, one month",
 "Q4 deep page (OFFSET)": "Q4 deep page (keyset)",
}
# also record: the function-on-column query even WITH the new index (proves the index alone is not enough)
results["rows"]["Q2 monthly revenue (function on column)"]["with_index_only"] = bench("Q2 function, index present", Q["Q2 monthly revenue (function on column)"])
for name, aft in after_map.items():
    results["rows"][name]["after"] = bench(aft, Q[aft])
    print("after ", name, results["rows"][name]["after"]["median_ms"], "ms", file=sys.stderr)

# sanity: confirm the optimized queries return the same answers as the slow ones
def scalar(stmt):
    return subprocess.run(PSQL + ["-c", stmt], check=True, capture_output=True, text=True).stdout.strip()
same_q2 = scalar(Q["Q2 monthly revenue (function on column)"]) == scalar(Q["Q2 monthly revenue (sargable range)"])
off = scalar(f"SELECT md5(string_agg(order_id::text, ',')) FROM ({Q['Q4 deep page (OFFSET)']}) s")
key = scalar(f"SELECT md5(string_agg(order_id::text, ',')) FROM ({Q['Q4 deep page (keyset)']}) s")
results["correctness"] = {"Q2 same result": same_q2, "Q4 same 50 rows": off == key}
print(json.dumps(results, indent=2))
