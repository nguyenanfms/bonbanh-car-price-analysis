# Chạy Bonbanh Analytics bằng Docker

## Chạy lần đầu

Mở Docker Desktop và mở PowerShell ở thư mục gốc chứa `compose.yaml`. Nếu cần đăng nhập quản trị, tạo `.env` từ tệp mẫu rồi mở tệp để đặt `BONBANH_ADMIN_PASSWORD`. Giữ lại `.env` nếu đã có.

```powershell
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
docker compose up -d --build --wait
```

Web mặc định dùng cổng `8766`. Nếu cổng đã có ứng dụng khác dùng, đổi `BONBANH_PORT` trong `.env` trước khi khởi động. Docker nạp dữ liệu mẫu và model khi chạy lần đầu.

## Mở lại hoặc cập nhật bản chạy

Mở Docker Desktop trước. Nếu đã build và chưa sửa mã nguồn, dùng lại image hiện có.

```powershell
docker compose up -d --wait
```

Sau khi cập nhật mã, chạy lại bằng `docker compose up -d --build --wait`.

## Kiểm tra và dừng

```powershell
docker compose ps
docker compose logs --tail 100 api worker
docker compose down
```

Lệnh `down` giữ lại các volume chứa dữ liệu, checkpoint và model. Khi cần tạm dừng container để mở lại, dùng `docker compose stop` rồi `docker compose start`.
