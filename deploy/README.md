# Bonbanh Analytics

Ứng dụng đồ án DS111. Nguồn tin là [Bonbanh.com](https://bonbanh.com/oto). Giao diện và các chỉ số tham khảo báo cáo Power BI trong repo.

Chạy từ thư mục `car'sprice_analysis` sau khi Docker Desktop đã chạy:

```powershell
docker compose up -d --build
```

Mở [Bonbanh Analytics](http://localhost:8766/dashboard). Trang định giá và dự đoán dùng dữ liệu mẫu và XGBoost có sẵn. Xem [OpenAPI](http://localhost:8766/api/openapi.json) khi ứng dụng đang chạy.

Thêm `BONBANH_ADMIN_PASSWORD` vào tệp `.env` để bật các thao tác quản trị. Dùng mật khẩu riêng cho ứng dụng. Nếu cổng mặc định đã được sử dụng, đặt `BONBANH_PORT` trong cùng tệp. Khi triển khai trên VPS, đặt cổng loopback sau reverse proxy HTTPS.

Trong **Data Pipeline**, đăng nhập để thu thập từ Bonbanh hoặc nhập CSV đúng cấu trúc `bonbanh_eda_clean.csv`. Chế độ bổ sung quét 12 trang đầu, cập nhật theo mã tin và giữ các tin vắng mặt. Chế độ toàn bộ dùng CSV đầy đủ của đợt thu thập làm bản dữ liệu mới. Dashboard tải lại dữ liệu sau khi giao dịch công bố hoàn tất. Tác vụ lỗi có thể chạy lại bằng checkpoint của cùng lượt. Kiểm tra log worker bằng `docker compose logs worker`.

Trong **Quản lý model**, bắt đầu huấn luyện, xem MAE, RMSE và R² trên tập kiểm thử, rồi chọn phiên bản cần kích hoạt. XGBoost tính đóng góp SHAP trực tiếp từ cùng cây dùng để dự đoán. Khoảng giá tham khảo lấy Q1, trung vị và Q3 của ít nhất 10 xe cũ đang rao cùng hãng, dòng, phiên bản, năm và nhóm 20.000 km.

PostgreSQL lưu dữ liệu đã công bố, lịch sử thay đổi và danh mục model. Volume trạng thái lưu checkpoint, dữ liệu thô và model huấn luyện. Redis giữ hàng đợi. `docker compose down` giữ các volume để lần chạy tiếp theo dùng lại.
