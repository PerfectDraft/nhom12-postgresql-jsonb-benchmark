# Nhóm 12 · Mã nguồn PostgreSQL và chỉ mục JSONB

Bài tập lớn môn Hệ quản trị cơ sở dữ liệu, lớp INT3202 1. Đề tài: Đánh giá hiệu năng và chi phí lưu trữ của GIN và expression index cho truy vấn thuộc tính JSONB trong PostgreSQL.

- `benchmark/`: script sinh dữ liệu, đo đọc, đo ghi, trích execution plan và vẽ biểu đồ.
- `benchmark/results/`: số liệu gốc ngày 26/11/2026 trên PostgreSQL 18.7, ba quy mô 100 nghìn, 1 triệu và 5 triệu dòng.
- `benchmark/bench_skew.py`: thực nghiệm bổ sung ngày 28/12/2026 trên dữ liệu phân bố lệch, xem [kết quả](benchmark/README.md#thực-nghiệm-bổ-sung-phân-bố-đều-và-phân-bố-lệch).
- `demo/`: kịch bản psql và log của Hình 1.2, 1.3.

Các số mục và số trang dưới đây theo bản báo cáo 41 trang của Nhóm 12. Số trang là số in ở chân trang.

## Tìm code theo báo cáo

| Chỗ dùng trong báo cáo | Tệp trong gói | Đoạn cần xem hoặc kết quả dùng để đối chiếu |
| --- | --- | --- |
| 1.5, tr. 7–8 · Hình 1.2 | [demo/psql_demo.sql](demo/psql_demo.sql) | Từ `DEMO_FIGURE_12`: kiểm tra phiên bản, tạo bảng tạm, thêm ba sản phẩm, truy vấn, sửa, xóa và kiểm tra giá sau ROLLBACK. |
| 1.5, tr. 7–8 · Hình 1.3 | [demo/psql_demo.sql](demo/psql_demo.sql) | Từ `DEMO_FIGURE_13`: thêm 100.000 dòng, chạy cùng một EXPLAIN ANALYZE trước và sau khi tạo GIN jsonb_path_ops. [Log của hai hình](demo/psql_demo.txt). |
| 2.2.1, tr. 17 · Môi trường | [00_config.sql](benchmark/00_config.sql), [db_env.py](benchmark/db_env.py) | Bảy tham số PostgreSQL của phép đo và cách runner đọc kết nối. 00_config.sql dùng ALTER SYSTEM, chỉ áp trên instance dành riêng cho thí nghiệm. |
| 2.2.2, tr. 17 · Dữ liệu | [01_init_func.sql](benchmark/01_init_func.sql), [load_data.py](benchmark/load_data.py) | Hàm gen_product và runner nạp bộ 100k, 1M, 5M dòng. Khi làm thủ công bằng psql, xem [02_load.sql](benchmark/02_load.sql) và [03_check_dist.sql](benchmark/03_check_dist.sql). |
| 2.1 và 2.2.3, tr. 9–19 · Chỉ mục và truy vấn | [bench.py](benchmark/bench.py) | `CONFIGS` định nghĩa C0–C3. `QUERIES` chứa toàn bộ 19 truy vấn, gồm cả J1. `EQUIVALENT_PAIRS` liệt kê bốn cặp điều kiện cần đối chiếu. |
| 2.3–2.4, tr. 19–22 · Dựng chỉ mục và đo đọc | [bench.py](benchmark/bench.py), [analyze.py](benchmark/analyze.py) | bench.py ghi build_*.csv, results_*.csv và plans_*.json. analyze.py tổng hợp bảng, vẽ biểu đồ dung lượng, thời gian dựng và độ chọn lọc. Dung lượng trong biểu đồ gốc tính bằng MiB. |
| 2.5, tr. 22 và Phụ lục 4, tr. 32–33 · Kế hoạch thực thi | [extract_plans.py](benchmark/extract_plans.py) | Chạy EXPLAIN (ANALYZE, BUFFERS) cho các trường hợp tiêu biểu, xuất explain_samples_products_1m.txt để đọc từng node và index. |
| 2.6, tr. 23–24 · Chi phí ghi | [write_cost.py](benchmark/write_cost.py), [04_write_cost.sql](benchmark/04_write_cost.sql) | Runner dùng cho số liệu báo cáo đo INSERT, hai kiểu UPDATE và VACUUM trên năm cấu hình. File SQL minh họa một lượt trên cấu hình đã tạo. |
| 2.7, tr. 24 và Phụ lục 1–3, tr. 30–31 | [analyze.py](benchmark/analyze.py) | Ba bảng pivot theo quy mô phục vụ phụ lục. Mục 2.7 tổng hợp các kết quả đo đọc, ghi và kế hoạch thực thi ở trên. |

## Chạy riêng demo Hình 1.2 và 1.3

Dùng PostgreSQL 18 có psql trong PATH. Mở PowerShell tại thư mục gốc của repo. Thay tên database và tài khoản bằng thông tin máy của bạn nếu cần.

~~~powershell
psql -X -U postgres -d postgres -v ON_ERROR_STOP=1 -f .\demo\psql_demo.sql
~~~

Kịch bản dùng bảng tạm trong một phiên psql. Đối chiếu hai lượt lọc trả 1.000 dòng và tên node trước/sau tạo GIN với demo/psql_demo.txt. Thời gian chạy phụ thuộc máy.

## Chạy benchmark Phần 2

Mở [hướng dẫn chạy benchmark](benchmark/README.md) để tạo database thử nghiệm, cấu hình kết nối, cài thư viện Python, chạy thử 100k rồi chạy đủ ba quy mô. Bắt đầu bằng `cd benchmark` trong PowerShell. Các runner tạo lại bảng đích và thay đổi index phụ, nên dùng database thử nghiệm riêng. Kết quả mới nằm trong `benchmark/results/` và có thể ghi đè số liệu gốc, nên giữ lại một bản trước khi chạy.
