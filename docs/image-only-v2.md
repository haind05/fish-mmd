# So khớp trực tiếp dataset — retrieval-3.1.0

Phạm vi chính thức: lấy một ảnh trong dataset làm truy vấn, so với các ảnh còn lại.
Ảnh đã chuẩn hóa kích thước và hướng nên dùng lại đặc trưng trích trên ảnh gốc
(algorithm_version=1.1.0), không crop/resize lại vùng cá cho luồng dataset.
Các đặc trưng phiên bản 2 vẫn được giữ riêng trong CSDL để tham khảo.

## Trọng số cân bằng

Màu sắc, hình dạng, kết cấu: mỗi nhóm đúng 1/3 (hiển thị 33,33%).
Trong nhóm màu: HSV, spatial HSV, color moments, mỗi loại 1/9.
Trong nhóm hình dạng: geometry, Fourier, contour profile, mỗi loại 1/9.
Trong nhóm kết cấu: GLCM, Uniform LBP, mỗi loại 1/6.
Cả 8 đặc trưng có trọng số dương; tổng bằng 1.

Đây là lựa chọn thiết kế cân bằng, không phải trọng số tối ưu đã được chứng minh.
Không dùng tên/mã loài, tên file, người chấm hay phép thử biến đổi ảnh để chọn trọng số.

## Xếp hạng

`query.search_dataset` lấy vector theo ID từ index của PostgreSQL rồi gọi `Index.rank`.
Chỉ đọc pixel để hiển thị ảnh/mask/contour; không trích rút lại để tính điểm.
Loại tất cả ứng viên có hash pixel nguồn giống query.

- HSV và LBP: Hellinger trên histogram L1.
- Spatial HSV: trung bình Hellinger các vùng; bỏ cặp ô cùng rỗng,
  khoảng cách bằng 1 nếu chỉ một ô rỗng.
- GLCM, geometry, Fourier: chia chênh lệch từng chiều cho std gallery,
  tính RMS rồi ánh xạ `d=r/(1+r)`; std dưới 1e-8 dùng mẫu số 1.
- Color Moment: trung bình ba RMS riêng của mean, std và τ trên RGB/255, theo PDF trang 67; không chia std gallery hoặc ánh xạ r/(1+r).
- Contour profile: RMS giữa profile đã chuẩn hóa, rồi `d=r/(1+r)`.

Chuẩn hóa dùng cùng gallery cho mọi truy vấn, không fit lại theo từng query.
`D=Σw×d`, `S=1-D`. Sắp D tăng dần, lấy 5 ảnh; hòa điểm thì dùng thứ tự hash nội dung.
Tên file chỉ để tìm file ảnh, không quyết định điểm hoặc thứ hạng.

## Kiểm tra toàn dataset

Lần lượt dùng toàn bộ 1.000 ảnh làm truy vấn. Kiểm tra đủ 5 kết quả,
loại chính ảnh nguồn và bản trùng pixel, D tăng dần, giá trị hữu hạn,
tổng đóng góp bằng D. Lưu top 5 của mỗi query ở `outputs/dataset-balanced/dataset_queries.json`.
Không tạo JPEG/resize/giảm sáng, không chia calibration/test, không tìm trọng số bằng độ bền.
Không có relevance độc lập nên không tính accuracy, Precision/Recall/mAP/nDCG theo loài.
Kết quả kiểm tra nhất quán không phải chứng minh 5 ảnh giống nhất theo cảm nhận con người.

## Chạy

```powershell
docker compose up -d --wait
.venv/Scripts/python -m fish_features.web
```

Mở http://127.0.0.1:8000, chọn ảnh trong thư viện, bấm dùng ảnh tìm tương đồng.
Upload vẫn được giữ như lựa chọn bổ sung, dùng cùng cấu hình khoảng cách/trọng số.

Tái lập kiểm tra:

```powershell
.venv/Scripts/python -m fish_features evaluate --output outputs/dataset-balanced --activate
```

`--activate` công bố profile, `docs/task4_evaluation.json` và `docs/automatic-results.md`.
Không có cờ này chỉ ghi kết quả vào thư mục output.
