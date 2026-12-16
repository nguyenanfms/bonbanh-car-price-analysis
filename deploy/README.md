# Deploy Bonbanh Analytics

Bản Docker của đồ án DS111 dùng dữ liệu từ [Bonbanh.com](https://bonbanh.com/oto). Ứng dụng có dữ liệu mẫu và model XGBoost để mở dashboard và dự đoán ngay sau khi chạy.

## Chạy trên máy

Mở Docker Desktop rồi chạy từ thư mục gốc `car'sprice_analysis`, nơi có `compose.yaml`.

```powershell
Copy-Item -LiteralPath .env.example -Destination .env
docker compose up -d --build
```

Nếu đã có `.env`, dùng lại tệp đó. Đặt `BONBANH_ADMIN_PASSWORD` để bật thao tác quản trị. Dùng `BONBANH_PORT` nếu cần đổi cổng mặc định `8766`. Trên VPS, giữ cổng nội bộ và truy cập qua reverse proxy HTTPS.

Mở [Tổng quan](http://localhost:8766/dashboard) hoặc xem [OpenAPI](http://localhost:8766/api/openapi.json).

## Luồng dữ liệu

```mermaid
flowchart LR
    Browser["Trình duyệt"] --> Web["Web · React / Nginx"]
    Web --> API["FastAPI"]
    API --> DB[("PostgreSQL")]
    API --> Redis["Hàng đợi · Redis"]
    Redis --> Worker["Celery worker"]
    Worker --> Source["Bonbanh.com"]
    Worker --> DB
    Worker --> State[("Volume · checkpoint và model")]
```

## Dùng dashboard

- **Bộ dữ liệu** lọc theo ngày đăng hoặc ngày ghi nhận.
- **Data Pipeline** bổ sung tin theo checkpoint và có thể cập nhật tin cũ qua CSV. Chọn **Tiếp tục** để chạy lại từ tiến độ đã lưu. Xem số tin mới theo ngày trong **Lịch sử tác vụ**.
- **Cập nhật trạng thái** trên Tổng quan kiểm tra các tin đang rao hoặc chưa xác minh. Dashboard cập nhật sau mỗi nhóm. Worker chỉ đánh dấu đã bán khi trang gốc xác nhận đúng mã tin.
- **Quản lý model** cho phép huấn luyện, xem MAE, RMSE và R², rồi chọn phiên bản để dùng. Trang dự đoán hiển thị đóng góp SHAP của từng biến. Khoảng giá tham khảo cần ít nhất 10 tin rao tương đồng.

Tốc độ kiểm tra mặc định là 2 yêu cầu/giây, với tối đa 8 kết nối. Hai giá trị này nằm trong `BONBANH_STATUS_RPS` và `BONBANH_STATUS_CONNECTIONS`. Chỉ tăng tốc khi nguồn cho phép. Quét toàn bộ hiện chưa đạt mốc 20 phút. API `POST /api/admin/status-checks` có tham số `limit` từ 1 đến 1000 để thử trên một nhóm nhỏ.

## Xem log và dừng

```powershell
docker compose logs worker
docker compose down
```

`docker compose down` giữ các volume chứa dữ liệu, checkpoint và model. Tránh dùng `--volumes` nếu muốn giữ chúng cho lần chạy sau.
