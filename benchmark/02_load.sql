-- Script nạp dữ liệu cho psql: psql -U postgres -v tbl=products_100k -v n=100000 -f 02_load.sql
\timing on
DROP TABLE IF EXISTS :"tbl";
CREATE TABLE :"tbl" (id bigserial PRIMARY KEY, data jsonb NOT NULL);
SELECT setseed(0.42);
INSERT INTO :"tbl" (data) SELECT gen_product(g) FROM generate_series(1, :n) g;
VACUUM ANALYZE :"tbl";
SELECT pg_size_pretty(pg_total_relation_size(:'tbl')) AS table_size;
