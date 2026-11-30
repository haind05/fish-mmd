# Mục 4 — So khớp ảnh cá trong dataset

Phiên bản chính thức: retrieval-3.1.0, ba nhóm màu/hình dạng/kết cấu cân bằng 1/3.

## 4a. Module

`ID ảnh → vector đã lưu trong PostgreSQL → khoảng cách 8 nhóm → tổng D → loại ảnh nguồn → top 5`.
`query.search_dataset` nhận ID, `retrieval.Index` tính điểm và thứ hạng;
web hiển thị ảnh, mask, vector và đóng góp từng nhóm.

## 4b. Kết quả trung gian

Web và JSON có 8 vector của query/kết quả, d, w, w×d, D và S=1−D,
mean/std gallery và config_id. Ví dụ hiện tại: task4_example.json.

## 4c. Đánh giá

Kiểm tra nhất quán toàn bộ 1.000 truy vấn dataset, không đánh giá theo mã loài.
Không gọi cấu hình cân bằng là cấu hình tối ưu theo thị giác.
Xem [phương pháp](image-only-v2.md) và [kết quả](automatic-results.md).
