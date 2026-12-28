\set ECHO none
SET search_path TO pg_temp;
\echo DEMO_FIGURE_12
\set ECHO all
SELECT version();
CREATE TEMP TABLE products (
  id    serial PRIMARY KEY,
  name  text NOT NULL,
  price numeric(12,2) CHECK (price >= 0),
  data  jsonb
);
INSERT INTO products (name, price, data) VALUES
  ('Dien thoai A', 7990000,  '{"brand": "Apple", "tags": ["sale", "new"]}'),
  ('Ao thun B',    199000,   '{"brand": "Uniqlo", "size": "M"}'),
  ('Laptop C',     18500000, '{"brand": "Dell", "specs": {"ram_gb": 16}}');
SELECT id, name, price FROM products WHERE price < 10000000 ORDER BY price;
SELECT name, data ->> 'brand' AS brand FROM products WHERE data @> '{"brand": "Dell"}';
UPDATE products SET price = price * 0.9 WHERE data -> 'tags' ? 'sale';
DELETE FROM products WHERE name = 'Ao thun B';
BEGIN;
UPDATE products SET price = 0;
ROLLBACK;
SELECT id, name, price FROM products ORDER BY id;
\set ECHO none
\echo DEMO_FIGURE_13
\set ECHO all
INSERT INTO products (name, price, data)
SELECT 'SP ' || g, round((random() * 1000000)::numeric, 2),
       jsonb_build_object('brand', 'brand_' || (g % 100))
FROM generate_series(1, 100000) AS g;
ANALYZE products;
EXPLAIN ANALYZE SELECT * FROM products WHERE data @> '{"brand": "brand_7"}';
CREATE INDEX idx_products_data ON products USING gin (data jsonb_path_ops);
EXPLAIN ANALYZE SELECT * FROM products WHERE data @> '{"brand": "brand_7"}';
\set ECHO none
\echo DEMO_END
