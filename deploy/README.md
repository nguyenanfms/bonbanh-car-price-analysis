# Bonbanh Analytics

Ứng dụng đồ án DS111. Nguồn tin là [Bonbanh.com](https://bonbanh.com/oto). Giao diện và các chỉ số tham khảo báo cáo Power BI trong repo.

Chạy từ thư mục `car'sprice_analysis` sau khi Docker Desktop đã chạy:

```powershell
docker compose up -d --build
```

Mở [Bonbanh Analytics](http://localhost:8766/dashboard). Trang định giá và dự đoán dùng dữ liệu mẫu và XGBoost có sẵn. Xem [OpenAPI](http://localhost:8766/api/openapi.json) khi ứng dụng đang chạy.

Trang **Bộ dữ liệu** hiển thị ngày đăng lấy từ trang Bonbanh và ngày tin được ghi nhận vào bộ dữ liệu. Có thể lọc theo từng loại ngày. Tệp `bonbanh_posted_dates.csv` lưu mã tin và ngày đăng trích từ checkpoint của đợt mẫu. Tin thiếu ngày đăng hiển thị dấu gạch ngang.

Thêm `BONBANH_ADMIN_PASSWORD` vào tệp `.env` để bật các thao tác quản trị. Dùng mật khẩu riêng cho ứng dụng. Nếu cổng mặc định đã được sử dụng, đặt `BONBANH_PORT` trong cùng tệp. Khi triển khai trên VPS, đặt cổng loopback sau reverse proxy HTTPS.

Trong **Data Pipeline**, đăng nhập và chọn **Bổ sung tin mới**. Worker quét toàn bộ danh sách công khai hiện có, đối chiếu mã tin với PostgreSQL và chỉ tải chi tiết, tiền xử lý các mã chưa lưu. Khoảng kiểm tra tính từ ngày checkpoint gần nhất đến lúc bắt đầu đợt quét theo giờ Việt Nam, bao gồm ngày checkpoint. Nếu tìm thấy tin còn truy cập được ngoài khoảng này, worker cũng bổ sung và thống kê theo ngày đăng thực tế.

PostgreSQL lưu checkpoint cùng giao dịch công bố. Lần đầu lấy mốc từ bộ dữ liệu ngày 07/12/2026. Khi thiếu trang hoặc gặp lỗi có thể thử lại, worker giữ mốc cũ. Chọn **Tiếp tục** để dùng lại trang đã tải và checkpoint SQLite của đợt đó. HTTP 404 và 410 được tính riêng là tin đã biến mất khỏi nguồn. Số tin mới theo ngày nằm trong **Lịch sử tác vụ**. Ngày có 0 tin mới chỉ phản ánh kết quả của đợt quét danh sách công khai.

Nhập CSV bổ sung có thể cập nhật các mã tin đã có. Chế độ thay toàn bộ dùng dữ liệu của đợt thu thập làm bản dữ liệu mới. Dashboard tải lại dữ liệu sau khi giao dịch công bố hoàn tất. Kiểm tra log bằng `docker compose logs worker`.

Nút **Kiểm tra xe đã bán** đọc trực tiếp URL gốc của toàn bộ tin đang rao hoặc chưa xác minh trong bộ dữ liệu tại lúc bắt đầu. Worker lưu danh sách, kiểm tra theo nhóm tối đa 300 tin và công bố mỗi nhóm thành công lên Tổng quan. Khi dừng hoặc gặp lỗi, chọn **Tiếp tục** để đọc lại từ nhóm đang dở. Chỉ tín hiệu đã bán trên trang đúng mã tin mới chuyển trạng thái. Tin thiếu liên kết hoặc không mở được được báo riêng. Checkpoint thu thập tin mới giữ nguyên. API quản trị `POST /api/admin/status-checks` mặc định kiểm tra toàn bộ và có tham số `limit` tùy chọn cho lượt thử từ 1 đến 1000.

Trong **Quản lý model**, bắt đầu huấn luyện, xem MAE, RMSE và R² trên tập kiểm thử, rồi chọn phiên bản cần kích hoạt. XGBoost tính đóng góp SHAP trực tiếp từ cùng cây dùng để dự đoán. Khoảng giá tham khảo lấy Q1, trung vị và Q3 của ít nhất 10 xe cũ đang rao cùng hãng, dòng, phiên bản, năm và nhóm 20.000 km.

PostgreSQL lưu dữ liệu đã công bố, lịch sử thay đổi và danh mục model. Volume trạng thái lưu checkpoint, dữ liệu thô và model huấn luyện. Redis giữ hàng đợi. `docker compose down` giữ các volume để lần chạy tiếp theo dùng lại.
### Tốc độ kiểm tra trạng thái

Nút **Cập nhật trạng thái** trên Tổng quan dùng cùng tác vụ với Data Pipeline. Người xem thấy tiến độ và quản trị viên có thể chạy, dừng hoặc tiếp tục. Tổng quan cập nhật sau mỗi nhóm đã ghi vào PostgreSQL.

Worker dùng một phiên HTTP với kết nối tái sử dụng. `BONBANH_STATUS_RPS` mặc định là 2 yêu cầu/giây và `BONBANH_STATUS_CONNECTIONS` mặc định là 8 kết nối. Worker tuân theo giới hạn robots.txt nếu nguồn công bố. Chỉ tăng cấu hình sau khi Bonbanh cho phép tốc độ cao hơn. Với khoảng 32.183 tin, mức tối thiểu lý thuyết để đạt 20 phút là gần 27 tin/giây. Kết quả chỉ đạt mục tiêu khi tất cả mã tin trong phạm vi đều được xác minh trong dưới 20 phút.
