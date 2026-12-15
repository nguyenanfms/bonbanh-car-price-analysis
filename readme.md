# phân tích giá xe ô tô cũ

Đồ án DS111.R11 phân tích các yếu tố liên quan đến giá rao và hỗ trợ tham khảo giá xe cũ trên Bonbanh.

## dữ liệu

Dữ liệu thu thập ngày 07/12/2026 gồm 27.899 tin. Tập modeling có 22.434 tin xe cũ đang rao hoặc được đánh dấu đã bán, có giá rao hợp lệ. Dữ liệu phân tích giá rao đang hoạt động gồm 22.305 tin xe cũ.

- [Thông tin dữ liệu](data/bonbanh/readme.md)
- [Từ điển dữ liệu](docs/bonbanh_data_dictionary.md)

Bản raw dùng mã nhóm thay cho nội dung mô tả để phục vụ phân tích và tái lập cách chia tập.

## notebook

Chạy các notebook từ thư mục gốc của repo hoặc thư mục `notebooks`.

1. [crawl.ipynb](notebooks/crawl.ipynb) thu thập và xuất dữ liệu.
2. [eda_nguoi_ban.ipynb](notebooks/eda_nguoi_ban.ipynb) phân tích dữ liệu và đối chiếu giá xe tương đồng.
3. [preprocess.ipynb](notebooks/preprocess.ipynb) làm sạch dữ liệu và chia tập.
4. [modeling.ipynb](notebooks/modeling.ipynb) so sánh mô hình và giải thích bằng SHAP.

Cài thư viện và chọn kernel của môi trường `.venv`.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Notebook crawl mặc định dùng dữ liệu đã có. Để thu thập đợt mới, đổi `RUN_ID` và bật `COLLECT`.

## dashboard

Mở [Bonbanh.pbip](power-bi/Bonbanh.pbip) bằng Power BI Desktop, sau đó chọn **Refresh**. Trang tổng quan thống kê dữ liệu, còn trang định giá tham khảo so sánh giá rao của các xe tương đồng. [Hướng dẫn mở dashboard](power-bi/readme.md)

## kết quả mô hình

| Mô hình | MAE validation | MAE test |
| --- | ---: | ---: |
| XGBoost điều chỉnh + dung tích | 67,00 | 70,73 |

MAE tính theo triệu đồng. Mô hình được chọn theo sai số validation. Giá dự đoán và giá tham khảo trên dashboard được tính từ giá rao trong dữ liệu.
