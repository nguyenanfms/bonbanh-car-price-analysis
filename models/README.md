# Dự đoán giá xe

Chạy từ thư mục gốc của repo:

```powershell
.\.venv\Scripts\python.exe "car'sprice_analysis/src/bonbanh/price_app.py"
```

Mở http://127.0.0.1:8765/ hoặc dùng nút Dự đoán XGBoost trong Power BI Desktop. Để chạy trên máy khác, cần Python với các gói trong requirements.txt, dữ liệu modeling và mô hình `xgboost_price.joblib`.

Huấn luyện lại mô hình bằng `train_price_model.py`. Bộ mã hóa, mô hình và thông số điền thiếu được lưu chung trong tệp joblib. Chỉ tải mô hình từ nguồn tin cậy.

Năm dữ liệu huấn luyện là 2026. Các giá trị số thiếu được điền trung vị tập train và biến phân loại thiếu được gán nhãn missing. Giá rao dự đoán tính bằng triệu đồng.
