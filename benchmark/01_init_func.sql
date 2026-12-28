-- Hàm sinh một sản phẩm JSONB với độ chọn lọc được kiểm soát trước
CREATE OR REPLACE FUNCTION gen_product(g bigint) RETURNS jsonb
LANGUAGE sql VOLATILE AS $$
    SELECT jsonb_build_object(
        'name',     'San pham ' || g,
        'brand',    'brand_' || floor(random()*1000)::int,
        'category', 'cat_'   || floor(random()*100)::int,
        'color',    'color_' || floor(random()*10)::int,
        'in_stock', random() < 0.5,
        'price',    round((random()*10000)::numeric, 2),
        'rating',   round((1 + random()*4)::numeric, 1),
        'tags',     jsonb_build_array(
                        'tag_' || floor(random()*100)::int,
                        'tag_' || floor(random()*100)::int,
                        'tag_' || floor(random()*100)::int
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
