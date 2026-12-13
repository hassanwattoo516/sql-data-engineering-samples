-- Synthetic e-commerce dataset (all data is randomly generated, nothing real).
-- Benchmark engine: PostgreSQL 16. T-SQL versions for SQL Server are in /tsql.
SELECT setseed(0.42);

DROP TABLE IF EXISTS order_items, orders, products, customers;

CREATE TABLE customers (
    customer_id   integer PRIMARY KEY,
    full_name     text        NOT NULL,
    country       text        NOT NULL,
    created_at    date        NOT NULL
);

CREATE TABLE products (
    product_id    integer PRIMARY KEY,
    category      text           NOT NULL,
    list_price    numeric(10,2)  NOT NULL
);

CREATE TABLE orders (
    order_id      integer PRIMARY KEY,
    customer_id   integer       NOT NULL,
    order_date    date          NOT NULL,
    status        text          NOT NULL,
    total_amount  numeric(12,2) NOT NULL
);

CREATE TABLE order_items (
    item_id       integer PRIMARY KEY,
    order_id      integer       NOT NULL,
    product_id    integer       NOT NULL,
    quantity      integer       NOT NULL,
    unit_price    numeric(10,2) NOT NULL
);

INSERT INTO customers
SELECT g,
       'Customer ' || g,
       (ARRAY['PK','US','GB','AE','DE','CA','AU','SA'])[1 + floor(random()*8)::int],
       DATE '2020-01-01' + (random()*1800)::int
FROM generate_series(1, 200000) g;

INSERT INTO products
SELECT g,
       (ARRAY['Electronics','Home','Grocery','Fashion','Sports','Books','Toys','Beauty'])[1 + floor(random()*8)::int],
       round((5 + random()*495)::numeric, 2)
FROM generate_series(1, 5000) g;

INSERT INTO orders
SELECT g,
       1 + floor(random()*200000)::int,
       DATE '2023-01-01' + (random()*1429)::int,
       (ARRAY['Completed','Completed','Completed','Shipped','Cancelled','Returned'])[1 + floor(random()*6)::int],
       round((10 + random()*990)::numeric, 2)
FROM generate_series(1, 2000000) g;

INSERT INTO order_items
SELECT g,
       1 + floor(random()*2000000)::int,
       1 + floor(random()*5000)::int,
       1 + floor(random()*5)::int,
       round((5 + random()*495)::numeric, 2)
FROM generate_series(1, 5000000) g;

ANALYZE;
SELECT 'customers' t, count(*) FROM customers
UNION ALL SELECT 'products', count(*) FROM products
UNION ALL SELECT 'orders', count(*) FROM orders
UNION ALL SELECT 'order_items', count(*) FROM order_items;
