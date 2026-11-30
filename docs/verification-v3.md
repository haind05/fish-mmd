# Kiểm chứng so khớp dataset — phiên bản 3

- Profile retrieval-3.1.0: màu, hình dạng, kết cấu mỗi nhóm 1/3.
- Dùng lại 1.000 vector trích từ ảnh dataset gốc, algorithm_version=1.1.0.
- Đã kiểm tra 1.000/1.000 truy vấn: đủ top 5, loại chính ảnh và bản trùng pixel,
  D tăng dần, khoảng cách hữu hạn, tổng đóng góp đúng D.
- 42 kiểm thử đạt với PostgreSQL, gồm truy vấn không trích rút, khoảng cách Color Moment theo PDF và ranh giới Spatial không chia hết.
- Phần màu sắc tái tính cho 1.000 ảnh; kiểm chứng độc lập các bảng PDF xem [đối chiếu màu sắc](color-report-alignment.md).
- Chrome đạt: truy vấn ID dùng stored_vectors, upload bổ sung, giải thích điểm,
  vector, tải JSON, xử lý ảnh lỗi và mobile không tràn ngang; không lỗi JavaScript.
- Không dùng nhãn loài hoặc biến đổi ảnh để chọn trọng số. Không báo cáo accuracy thị giác.

Báo cáo: docs/task4_evaluation.json. Top 5 từng query: outputs/dataset-balanced/dataset_queries.json.
