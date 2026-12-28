-- Kiểm tra phân bố độ chọn lọc: psql -U postgres -v tbl=products_100k -f 03_check_dist.sql
SELECT
    round(count(*) FILTER (WHERE data->>'brand' = 'brand_7')    * 100.0 / count(*), 3) AS brand_pct,
    round(count(*) FILTER (WHERE data->>'category' = 'cat_7')   * 100.0 / count(*), 3) AS cat_pct,
    round(count(*) FILTER (WHERE data->>'color' = 'color_3')    * 100.0 / count(*), 3) AS color_pct,
    round(count(*) FILTER (WHERE (data->>'in_stock')::boolean)  * 100.0 / count(*), 3) AS stock_pct,
    round(count(*) FILTER (WHERE data->'tags' ? 'tag_5')        * 100.0 / count(*), 3) AS tag_pct,
    round(count(*) FILTER (WHERE data ? 'discount')             * 100.0 / count(*), 3) AS discount_pct,
    round(count(*) FILTER (WHERE data ? 'warranty')             * 100.0 / count(*), 3) AS warranty_pct
FROM :"tbl";

SELECT jsonb_pretty(data) FROM :"tbl" LIMIT 1;
