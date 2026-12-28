# Thực nghiệm PostgreSQL JSONB

Bộ script đo hiệu năng đọc, dung lượng và thời gian dựng index, cùng chi phí ghi của GIN và B-tree expression index. Thực nghiệm chính dùng PostgreSQL 18.7 trên Windows, ba quy mô 100 nghìn, 1 triệu và 5 triệu dòng.

## Tệp và kết quả

| Tệp | Công việc |
| --- | --- |
| `00_config.sql` | Áp cấu hình PostgreSQL của nhóm trên instance thử nghiệm riêng |
| `01_init_func.sql` | Tạo hàm sinh sản phẩm JSONB |
| `02_load.sql`, `03_check_dist.sql` | Nạp và kiểm tra phân bố dữ liệu bằng psql |
| `04_write_cost.sql` | Chạy độc lập một lượt đo ghi với cấu hình index đã tạo |
| `db_env.py` | Đọc thiết lập kết nối |
| `load_data.py` | Nạp dữ liệu với seed 0,42, chạy VACUUM ANALYZE và lưu phân bố |
| `bench.py` | Đo 4 cấu hình × 19 truy vấn với 1 warm-up, 7 lượt đo đọc và mặc định 3 lượt dựng từng index |
| `write_cost.py` | Đo INSERT, UPDATE price, UPDATE rating và VACUUM với 5 cấu hình, mặc định 3 lượt |
| `extract_plans.py` | Lưu mẫu EXPLAIN (ANALYZE, BUFFERS) dạng văn bản |
| `05_init_func_skew.sql`, `bench_skew.py` | So sánh index trên dữ liệu phân bố đều và phân bố lệch |
| `analyze.py` | Tạo bảng pivot, bảng tổng hợp index và biểu đồ từ CSV |

Thư mục `results` chứa số liệu gốc ngày 26/11/2026. Đọc dist_*.json cho dung lượng bảng gốc và phân bố thực tế, env_*.json cho môi trường, build_*.csv cho từng index và results_*.csv cho thời gian đọc. plans_*.json chứa execution plan của lượt đo cuối. Bảng write_cost_*.csv là trung vị tính từ write_cost_*_raw.json. Với bảng 5M, dùng 1.756.758.016 bytes từ dist_products_5m.json vì dung lượng trong env_products_5m.json còn tính một index phụ tại lúc thu metadata.

## Chuẩn bị bản chạy riêng

1. Clone repo và vào thư mục benchmark. Đổi tên results thành results_reference trước khi chạy để giữ số liệu gốc. Runner tạo một thư mục results mới và có thể ghi đè các tệp trùng tên trong đó.
2. Tạo database thử nghiệm riêng trên PostgreSQL cục bộ, ví dụ chạy câu sau trong psql bằng tài khoản có quyền tạo database.

~~~sql
CREATE DATABASE btl_jsonb_test;
~~~

Chỉ trỏ script vào database thử nghiệm. load_data.py tạo lại bảng được chỉ định. Các runner đo cũng xóa index phụ trên bảng đích khi chuyển cấu hình.

3. Tạo môi trường Python 3.10 và cài các thư viện. Nhóm đã chạy thử với Python 3.10.11. Chạy các lệnh trong thư mục benchmark của bản sao.

~~~powershell
py -3.10 -m venv .venv
$benchPython = ".\.venv\Scripts\python.exe"
& $benchPython -m pip install "psycopg[binary]==3.3.9" "pandas==2.3.3" "matplotlib==3.10.9"
~~~

4. Tạo tệp .env trong cùng thư mục, thay tài khoản và mật khẩu bằng thông tin instance cục bộ. Khi chia sẻ gói, chỉ gửi script, README và kết quả đã chọn.

~~~dotenv
PGHOST=localhost
PGPORT=5432
PGDATABASE=btl_jsonb_test
PGUSER=postgres
PGPASSWORD=mat_khau_cua_ban
~~~

Có thể dùng PGDSN. Giá trị trong môi trường ưu tiên hơn cùng khóa trong .env. PGDSN, nếu có, cung cấp chuỗi kết nối thay cho các khóa PGHOST, PGPORT, PGDATABASE, PGUSER và PGPASSWORD. Kiểm tra kết nối và tên database trước khi chạy.

5. Để tái lập phép đo chính, dùng instance PostgreSQL dành riêng cho thí nghiệm. 00_config.sql dùng ALTER SYSTEM và ảnh hưởng toàn instance. Nếu cần áp cấu hình, chạy lệnh sau với quyền phù hợp, rồi restart instance để shared_buffers có hiệu lực. Sau khi kết nối lại, kiểm tra SHOW hoặc env_*.json để đối chiếu đủ 7 tham số. Bước chạy thử chỉ cần một PostgreSQL 18 hoạt động và database dùng riêng.

~~~powershell
psql -U postgres -d btl_jsonb_test -v ON_ERROR_STOP=1 -f .\00_config.sql
~~~

Nếu psql chưa nằm trong PATH, gọi bằng đường dẫn tới thư mục bin của PostgreSQL. Thiết lập của lượt đo gốc gồm shared_buffers = 1GB, work_mem = 64MB, maintenance_work_mem = 512MB, effective_cache_size = 4GB, max_parallel_workers_per_gather = 0, max_parallel_maintenance_workers = 0 và jit = off.

## Chạy thử trên 100 nghìn dòng

Chạy từng lệnh theo thứ tự và kiểm tra mã thoát trước khi tiếp tục.

~~~powershell
& $benchPython .\load_data.py products_smoke 100000
& $benchPython .\bench.py products_smoke
& $benchPython .\write_cost.py products_smoke --reps 3
& $benchPython .\extract_plans.py products_smoke
& $benchPython .\analyze.py
~~~

Đầu ra của lượt thử gồm 76 hàng đo đọc, 6 hàng dựng index, 15 lượt đo ghi trong JSON, 17 mẫu plan và 2 biểu đồ. Sau khi chạy, bảng còn 100.000 dòng với một index khóa chính. Thời gian của lượt thử phục vụ kiểm tra quy trình.

## Chạy thực nghiệm chính

Dùng một bản sao riêng hoặc đổi tên results của lượt thử thành results_smoke trước khi chạy. analyze.py tổng hợp các file `results_*.csv` và `build_*.csv` có trong thư mục `results` tại thời điểm chạy.

~~~powershell
& $benchPython .\load_data.py products_100k 100000
& $benchPython .\bench.py products_100k --build-reps 3
& $benchPython .\load_data.py products_1m 1000000
& $benchPython .\bench.py products_1m --build-reps 3
& $benchPython .\load_data.py products_5m 5000000
& $benchPython .\bench.py products_5m --build-reps 3
& $benchPython .\write_cost.py products_1m --reps 3
& $benchPython .\extract_plans.py products_1m
& $benchPython .\analyze.py
~~~

Ba bảng kết quả đọc có tổng cộng 228 hàng. Xác nhận cả bốn cặp truy vấn tương đương báo PASS cho từng quy mô. Lưu phiên bản PostgreSQL, cấu hình máy và các file trong results của từng lần chạy để đối chiếu. Phép đo đọc có warm-up, còn phép đo ghi lấy thời gian DML trong giao dịch được ROLLBACK và đo VACUUM riêng.

## Thực nghiệm bổ sung: phân bố đều và phân bố lệch

Bổ sung ngày 28/12/2026, sau buổi thuyết trình. Bộ dữ liệu chính sinh giá trị theo phân bố đều. Phần này kiểm tra kết luận có thay đổi không khi vài giá trị chiếm phần lớn số dòng.

- `05_init_func_skew.sql` định nghĩa `gen_product_skew`, cùng cấu trúc khóa với `gen_product`. brand, category, color và tags theo phân bố lũy thừa, price dồn về phía giá thấp. Các thuộc tính sinh độc lập với nhau.
- `bench_skew.py` nạp hai bảng cùng số dòng, cùng seed 0,42 rồi đo xen kẽ từng truy vấn trên hai bảng, 1 warm-up và 7 lượt đo.
- Kết quả nằm trong `results/skew_300k_*`.

~~~powershell
& $benchPython .\bench_skew.py --rows 300000
~~~

Trung vị thời gian (ms), 300 nghìn dòng mỗi bảng. `(seq)` là trường hợp planner chọn Seq Scan dù index có thể phục vụ. Dấu `–` là dạng điều kiện không áp dụng.

| Điều kiện | Phân bố | Tỷ lệ khớp (%) | C0 với @> | C1 jsonb_ops | C2 jsonb_path_ops | C0 với ->> | C3 B-tree |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| brand_0 | Đều | 0,096 | 91,14 | 2,44 | 0,64 | 69,09 | 0,51 |
| brand_0 | Lệch | 30,185 | 103,19 | 84,12 | 66,70 | 91,03 | 38,17 |
| brand_1 | Đều | 0,099 | 83,87 | 2,57 | 0,55 | 69,27 | 0,46 |
| brand_1 | Lệch | 13,421 | 105,60 | 47,11 | 36,02 | 86,51 | 26,28 |
| brand_9 | Đều | 0,111 | 93,92 | 2,48 | 0,57 | 76,39 | 0,56 |
| brand_9 | Lệch | 1,520 | 101,33 | 11,42 | 6,86 | 81,22 | 4,09 |
| brand_60 | Đều | 0,104 | 85,72 | 2,33 | 0,36 | 71,00 | 0,25 |
| brand_60 | Lệch | 0,107 | 104,16 | 2,52 | 0,38 | 72,67 | 0,26 |
| brand_500 | Đều | 0,094 | 100,48 | 2,63 | 0,31 | 73,03 | 0,23 |
| brand_500 | Lệch | 0,005 | 93,02 | 0,56 | 0,04 | 74,69 | 0,05 |
| cat_0 và color_0 | Đều | 0,101 | 100,30 | 8,17 | 1,50 | 69,62 | 3,16 |
| cat_0 và color_0 | Lệch | 13,681 | 111,69 | 78,50 | 51,68 | 95,64 | 57,55 |
| cat_0 và color_9 | Đều | 0,093 | 112,85 | 8,07 | 1,15 | 68,64 | 3,31 |
| cat_0 và color_9 | Lệch | 0,687 | 99,76 | 14,75 | 5,04 | 85,61 | 7,30 |
| cat_60 và color_9 | Đều | 0,100 | 104,59 | 8,17 | 0,98 | 73,50 | 2,78 |
| cat_60 và color_9 | Lệch | 0,002 | 98,03 | 6,01 | 0,14 | 81,32 | 0,87 |
| tags chứa tag_0 | Đều | 2,953 | 139,43 | 23,61 | 13,29 | – | – |
| tags chứa tag_0 | Lệch | 69,188 | 167,37 | 210,07 (seq) | 176,80 (seq) | – | – |
| tags chứa tag_60 | Đều | 2,962 | 149,91 | 17,37 | 13,83 | – | – |
| tags chứa tag_60 | Lệch | 0,345 | 146,60 | 4,38 | 2,09 | – | – |
| price 0..10 | Đều | 0,096 | – | – | – | 329,19 | 0,40 |
| price 0..10 | Lệch | 10,007 | – | – | – | 343,19 | 19,26 |
| price 0..100 | Đều | 1,004 | – | – | – | 344,07 | 3,46 |
| price 0..100 | Lệch | 21,502 | – | – | – | 353,20 | 31,92 |
| price 0..1000 | Đều | 10,005 | – | – | – | 345,99 | 20,54 |
| price 0..1000 | Lệch | 46,557 | – | – | – | 350,85 | 57,53 |
| price 0..5000 | Đều | 50,113 | – | – | – | 352,23 | 58,03 |
| price 0..5000 | Lệch | 79,461 | – | – | – | 360,56 | 360,89 (seq) |

Nhận xét trong phạm vi lượt đo này:

1. Trên dữ liệu lệch, lợi ích của index phụ thuộc vào giá trị được lọc. Cùng cột brand, C2 chỉ nhanh hơn C0 khoảng 1,5 lần với brand_0 (30,2% số dòng), nhưng giảm từ 104,16 ms xuống 0,38 ms với brand_60 (0,107%).
2. Khi tỷ lệ khớp gần nhau, hai phân bố cho thời gian gần nhau (brand_60: C2 là 0,36 và 0,38 ms, C3 là 0,25 và 0,26 ms). Tỷ lệ khớp giải thích khác biệt tốt hơn tên phân bố.
3. Planner chuyển sang Seq Scan với tag_0 (69,2%) trên cả hai GIN và với price 0..5000 (79,5%) trên C3.
4. Với cat_0 và color_0 trên dữ liệu lệch, planner chỉ dùng một B-tree index thay vì BitmapAnd như trên dữ liệu đều.
5. Ước lượng số dòng của B-tree expression index bám sát hơn GIN. Ví dụ brand_60 trên dữ liệu lệch có 321 dòng, C3 ước lượng 210 còn C1 ước lượng 6.061. Ước lượng phụ thuộc mẫu của ANALYZE nên có thể đổi giữa các lần chạy.

Giới hạn: một lượt chạy trên laptop dùng pin, dữ liệu tổng hợp, chưa đo chi phí ghi và chưa xét tương quan giữa các thuộc tính. Lượt này dùng `shared_buffers = 512MB` và `maintenance_work_mem = 256MB`, khác lượt đo chính, nên chỉ so hai phân bố với nhau và không ghép số mili giây với các bảng 100 nghìn, 1 triệu, 5 triệu dòng.
