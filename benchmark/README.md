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

