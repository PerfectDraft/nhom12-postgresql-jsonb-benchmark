-- Hàm sinh sản phẩm JSONB có phân bố LỆCH, cùng cấu trúc khóa với gen_product.
-- brand, category, color, tags: phân bố lũy thừa, giá trị số 0 phổ biến nhất.
--   Hạng r = floor((1 - (1 - (N+1)^-0.5) * u)^-2), u đều trên [0, 1), r trong 1..N.
-- price: 10000 * u^3, dồn về phía giá thấp.
-- Các khóa còn lại giữ như gen_product. Các thuộc tính được sinh độc lập với nhau.
CREATE OR REPLACE FUNCTION skew_rank(n int) RETURNS int
LANGUAGE sql VOLATILE AS $$
    SELECT least(n, floor(power(1 - (1 - power(n + 1, -0.5::float8)) * random(), -2))::int)
$$;

CREATE OR REPLACE FUNCTION gen_product_skew(g bigint) RETURNS jsonb
LANGUAGE sql VOLATILE AS $$
    SELECT jsonb_build_object(
        'name',     'San pham ' || g,
        'brand',    'brand_' || (skew_rank(1000) - 1),
        'category', 'cat_'   || (skew_rank(100) - 1),
        'color',    'color_' || (skew_rank(10) - 1),
        'in_stock', random() < 0.5,
        'price',    round((10000 * power(random(), 3))::numeric, 2),
        'rating',   round((1 + random()*4)::numeric, 1),
        'tags',     jsonb_build_array(
                        'tag_' || (skew_rank(100) - 1),
                        'tag_' || (skew_rank(100) - 1),
                        'tag_' || (skew_rank(100) - 1)
                    ),
        'specs',    jsonb_build_object(
                        'ram_gb',    (ARRAY[4,8,16,32])[1 + floor(random()*4)::int],
                        'weight_kg', round((0.5 + random()*3)::numeric, 2)
                    )
    )
    || CASE WHEN random() < 0.10  THEN jsonb_build_object('discount', floor(random()*50)::int)
            ELSE '{}'::jsonb END
    || CASE WHEN random() < 0.001 THEN '{"warranty": "24m"}'::jsonb
            ELSE '{}'::jsonb END
$$;
