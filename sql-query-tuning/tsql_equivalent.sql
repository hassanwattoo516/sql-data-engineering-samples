-- T-SQL equivalent of the PostgreSQL benchmark (SQL Server 2019+).
-- NOTE: NOT benchmarked. Numbers in the case study were measured on PostgreSQL 16 only.
-- Run on SQL Server Express / Developer with the same synthetic schema, then compare with:
--   SET STATISTICS IO, TIME ON;   and the actual execution plan.

-- Q1: customer order history  (Clustered scan -> index seek)
CREATE INDEX ix_orders_cust_date ON orders (customer_id, order_date DESC)
    INCLUDE (status, total_amount);
SELECT TOP (20) order_id, order_date, status, total_amount
FROM orders WHERE customer_id = 123456 ORDER BY order_date DESC;

-- Q2: monthly revenue. Non-sargable vs sargable
SELECT SUM(total_amount) FROM orders
WHERE YEAR(order_date) = 2025 AND MONTH(order_date) = 3;          -- scans
CREATE INDEX ix_orders_date_id ON orders (order_date, order_id) INCLUDE (total_amount);
SELECT SUM(total_amount) FROM orders
WHERE order_date >= '2025-03-01' AND order_date < '2025-04-01';   -- seek

-- Q3: top products for a month (join). Covering index on the child table
CREATE INDEX ix_items_order ON order_items (order_id)
    INCLUDE (product_id, quantity, unit_price);
SELECT TOP (10) oi.product_id, SUM(oi.quantity * oi.unit_price) AS revenue
FROM orders o JOIN order_items oi ON oi.order_id = o.order_id
WHERE o.order_date >= '2026-10-01' AND o.order_date < '2026-11-01'
GROUP BY oi.product_id ORDER BY revenue DESC;
-- Check the plan: Nested Loops + Index Seek vs Hash Match + Scan. Compare logical reads.

-- Q4: deep pagination. OFFSET vs keyset
SELECT order_id, order_date, total_amount FROM orders
ORDER BY order_date, order_id OFFSET 1500000 ROWS FETCH NEXT 50 ROWS ONLY;
-- Keyset: replace @d / @id with the last row of the previous page
DECLARE @d date = '2025-01-01', @id int = 0;  -- set from previous page
SELECT TOP (50) order_id, order_date, total_amount FROM orders
WHERE order_date > @d OR (order_date = @d AND order_id > @id)
ORDER BY order_date, order_id;
