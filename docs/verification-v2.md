# Kiểm chứng phiên bản 2 — 28/11/2026

> Tài liệu lịch sử. Phiên bản hiện tại so khớp trực tiếp dataset;
> xem [kiểm chứng phiên bản 3](verification-v3.md). Các số liệu biến đổi ảnh dưới đây không áp dụng cho cấu hình hiện tại.

- Trích rút lại 1.000/1.000 ảnh, 0 lỗi, 0 cảnh báo theo các quy tắc mặt nạ hiện có.
  Không coi việc không có cảnh báo là chứng minh mask chính xác tuyệt đối.
- Nạp PostgreSQL đủ 1.000 bộ vector phiên bản 2; giữ riêng đặc trưng cũ.
- Chọn trong 36 cấu hình trên 120 nguồn × 4 biến đổi; test 120 nguồn khác × 4 biến đổi.
- Cấu hình thắng trên tập hiệu chỉnh: màu 80%, hình dạng 10%, kết cấu 10%.
  Không dùng kết quả test để đổi lựa chọn. Bảng đối chiếu đầy đủ trong automatic-results.md.
- 39 kiểm thử đạt khi bật `RUN_DB_TESTS=1`, gồm kiểm thử PostgreSQL có rollback
  và từ chối cấu hình có trọng số 0% hoặc nhóm lớn dưới 10%.
- Kiểm tra 3 ảnh thật: vector khi truy vấn với tên ẩn danh khớp chính xác vector lưu;
  loại đúng ảnh nguồn, trả đủ 5 ảnh.
- Chrome/Playwright đạt: upload PNG, JPEG đổi kích thước, chọn ảnh dataset,
  xếp D tăng dần, tổng đóng góp đúng D, vector 8 nhóm, tải JSON, xử lý ảnh lỗi,
  hiển thị mobile không tràn ngang, không có lỗi JavaScript.
- Đã kiểm tra profile trên web khớp báo cáo và không còn bộ lọc loài.

Các lệnh kiểm chứng:

```powershell
$env:RUN_DB_TESTS='1'
.venv/Scripts/python -m pytest -q
.venv/Scripts/python scripts/verify_retrieval_browser.py
```

Ảnh chụp và JSON từ kiểm tra trình duyệt: `outputs/web-check/`.
Báo cáo đầy đủ: `outputs/evaluation-v2-positive/`; bản công bố: `docs/task4_evaluation.json`.
Config_id mới: `75d4419712d198c38d8c79ebe76096e86d6bac956dd7a6694f6a361f05376428`.

Các tỷ lệ tìm nguồn chỉ áp dụng cho bộ biến đổi tổng hợp đã kiểm tra;
không phải độ chính xác nhận dạng hoặc đánh giá thị giác giữa cá thể khác nhau.
