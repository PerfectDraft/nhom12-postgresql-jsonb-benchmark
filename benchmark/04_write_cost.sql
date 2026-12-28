-- write_cost.sql: chạy khi trên bảng chỉ có ĐÚNG MỘT cấu hình index
-- Cách chạy: psql -U postgres -v tbl=products_1m -f 04_write_cost.sql
\timing on
\echo '--- INSERT 10.000 dòng mới'
BEGIN;
INSERT INTO :"tbl" (data) SELECT gen_product(g) FROM generate_series(1, 10000) g;
ROLLBACK;

\echo '--- UPDATE khóa price (có trong B-tree C3)'
BEGIN;
UPDATE :"tbl"
SET data = jsonb_set(data, '{price}', to_jsonb(round((random()*10000)::numeric, 2)))
WHERE id <= 10000;
ROLLBACK;

\echo '--- UPDATE khóa rating (không có trong B-tree C3)'
BEGIN;
UPDATE :"tbl"
SET data = jsonb_set(data, '{rating}', to_jsonb(round((1 + random()*4)::numeric, 1)))
WHERE id <= 10000;
ROLLBACK;

\echo '--- VACUUM (dọn dẹp sau ghi)'
VACUUM :"tbl";
