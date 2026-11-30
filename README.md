# Lưu trữ và so khớp ảnh cá trong dataset

Phiên bản retrieval-3.1.0 dùng vector đã lưu của dataset, không đổi kích thước hoặc
trích rút lại khi truy vấn bằng ID. Màu sắc, hình dạng và kết cấu mỗi nhóm 1/3.
Không dùng tên/mã loài; không chọn trọng số bằng phép thử biến đổi ảnh.

## Chạy

```powershell
docker compose up -d --wait
.venv/Scripts/python -m fish_features.web
```

Mở http://127.0.0.1:8000. Chọn ảnh trong thư viện, mở chi tiết và bấm “Dùng ảnh này tìm tương đồng”.
Ảnh nguồn bị loại; xếp khoảng cách D tăng dần, lấy 5 ảnh. S=1−D không phải phần trăm giống nhau.
Upload và RMBG được giữ như lựa chọn bổ sung; xem docs/background-removal.md.

## Cài mới

Cần Python >=3.11, Docker Desktop Linux containers và images.zip ở thư mục gốc.

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m pip install -e .
docker compose up -d --wait
.venv/Scripts/python -m fish_features unpack
.venv/Scripts/python -m fish_features extract
.venv/Scripts/python -m fish_features db-init
.venv/Scripts/python -m fish_features db-load
.venv/Scripts/python -m fish_features evaluate --output outputs/dataset-balanced --activate
```

Extract mặc định dùng ảnh dataset gốc, algorithm_version=1.1.0.
Sau khi đổi ranh giới Spatial cần tái tính vector màu theo cấu hình mới. Không xóa volume Docker nếu muốn giữ CSDL.

## Kiểm chứng và tài liệu

```powershell
$env:RUN_DB_TESTS='1'
.venv/Scripts/python -m pytest -q
.venv/Scripts/python scripts/verify_retrieval_browser.py
```

- [Đối chiếu màu sắc với PDF](docs/color-report-alignment.md).
- [Phương pháp](docs/image-only-v2.md).
- [Kết quả so khớp toàn dataset](docs/automatic-results.md).
- [Mục 4](docs/muc4.md).
- Dữ liệu top 5 từng query: outputs/dataset-balanced/dataset_queries.json.

Cân bằng 1/3 là lựa chọn thiết kế minh bạch khi chưa có nhãn tương đồng,
không phải cấu hình tối ưu đã được chứng minh. Kiểm tra nhất quán không đo độ chính xác thị giác.
