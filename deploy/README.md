# Deploy Bonbanh Analytics

Bản Docker của đồ án DS111 dùng dữ liệu từ [Bonbanh.com](https://bonbanh.com/oto). Ứng dụng có sẵn dữ liệu mẫu và model XGBoost để xem thị trường xe và dự đoán giá.

![Ảnh chụp trang Tổng quan của Bonbanh Analytics](./overview.jpg)

## Chạy trên máy

Mở Docker Desktop rồi chạy lệnh trong thư mục có `compose.yaml`.

```powershell
docker compose up -d --build
```

Web chạy mặc định ở cổng `8766`. Để bật thao tác quản trị, tạo `.env` từ `.env.example` nếu chưa có rồi đặt `BONBANH_ADMIN_PASSWORD`.

Dùng `docker compose down` để dừng và giữ lại dữ liệu, checkpoint và model.
