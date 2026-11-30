# Đối chiếu màu sắc với BaoCao_BTL.pdf

Phiên bản retrieval-3.1.0, extraction algorithm_version=1.1.0.

- HSV: OpenCV HSV 8-bit, 12×4×4 bin, chuẩn hóa L1 trên mặt nạ cá,
  thứ tự V→S→H. Khoảng cách Hellinger; khớp bảng trang 61.
- Color Moment: RGB/255; mean, độ lệch chuẩn tổng thể (mẫu số N),
  căn bậc ba có dấu của moment trung tâm bậc ba. Giữ thứ tự 9 giá trị trang 67.
- Khoảng cách Color Moment: RMS riêng cho ba kênh của mean, std và τ,
  rồi trung bình ba RMS. Không chia std gallery, không ánh xạ r/(1+r).
  Khớp công thức trang 67 và ma trận trang 70.
- Spatial HSV: lưới 3×2 trên bounding box, histogram L1 riêng từng ô,
  trung bình Hellinger của các vùng tương ứng. Ranh giới dùng floor(k*W/3)
  và floor(k*H/2), tái lập bảng trang 77–78.

## Điểm không thống nhất bên trong PDF

Trang 74 viết ranh giới `k*floor(W/3)`, nhưng bảng kết quả trang 77–78
khớp `floor(k*W/3)` trên cả 5 ảnh minh họa. Mã nguồn chọn quy ước tái lập bảng.
Khi chỉnh báo cáo, cần sửa công thức trang 74 thành `x_min + floor(k*W/3)`
và diễn giải phần dư được phân bố theo các mốc này, không dồn hết vào cột cuối.
PDF gốc chưa được chỉnh sửa trong lần triển khai này.

## Kiểm chứng

```powershell
.venv/Scripts/python scripts/verify_report_colors.py
```

Script kiểm tra đủ ma trận HSV, Spatial và Color Moment của đúng 5 ảnh
minh họa theo số liệu PDF (làm tròn 4 chữ số). Đồng thời đối chiếu vector màu
trích lại với CSDL, histogram đếm bằng NumPy với OpenCV, và moment tính bằng
NumPy với phép cộng math.fsum độc lập.

Kết quả công bố: `docs/color-report-verification.json`.
Đổi ranh giới Spatial yêu cầu tạo config_id mới và tính lại vector màu;
không gán vector cũ vào cấu hình mới. Có thể chạy `scripts/migrate_report_colors.py`
để tái tính ba vector màu từ dữ liệu phiên bản 1.0.0 còn trong CSDL;
script kiểm tra hash ảnh, mask, bbox và giữ nguyên vector hình dạng/kết cấu.
Sau đó db-load và evaluate --activate bằng profile mới trước khi dùng trên web.
