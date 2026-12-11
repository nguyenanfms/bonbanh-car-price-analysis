# Phân tích giá rao ô tô trên Bonbanh

Đồ án DS111.R11 thu thập tin rao ô tô trên Bonbanh, phân tích các yếu tố liên quan đến giá và xây dựng mô hình ước lượng giá rao xe cũ. Bộ dữ liệu chính có 27.899 tin từ đợt 07/12/2026. Sau khi lọc xe cũ đang rao có giá hợp lệ, tập modeling có 22.305 tin.

[Xem sơ đồ thu thập dữ liệu](#thu-thập-dữ-liệu)

## Nguồn dữ liệu

[![Trang danh sách ô tô trên Bonbanh, có bộ lọc xe mới và xe cũ](assets/bonbanh-listings.png)](https://bonbanh.com/oto)

*Ảnh trang Bonbanh dùng để minh họa bộ lọc và cấu trúc tin rao. Thông tin liên hệ trên ảnh đã được che.*

Trang danh sách cung cấp mã tin, liên kết, giá rao và một số thông số xe. Trang chi tiết bổ sung thông số và mô tả do người bán đăng. Giá dùng trong đồ án là **giá rao**, kể cả với tin đã bán. [Từ điển dữ liệu](outputs/bonbanh_data_dictionary.md)

## Thu thập dữ liệu

![Lưu đồ thu thập tin Bonbanh, từ HTTP GET và đọc HTML tới ghép theo mã tin và xuất CSV 27 cột](assets/bonbanh-collection-overview.png)

1. **Lấy danh sách.** [`collect_all.py`](src/bonbanh/collect_all.py) gọi HTTP GET bằng `urllib.request`. BeautifulSoup đọc từng `li.car-item` để lấy URL, mã tin, giá rao và tỉnh. Script đối chiếu phân trang và khử trùng mã tin.
2. **Đọc chi tiết.** [`collect_details.py`](src/bonbanh/collect_details.py) kiểm tra `input#car_id`, lấy giá từ tiêu đề, thông số từ `#sgg` và mô tả từ `.des_txt`.
3. **Ghép và xuất CSV.** [`export_eda_raw.py`](src/bonbanh/export_eda_raw.py) đối chiếu mã tin và URL, ưu tiên trường chi tiết hợp lệ và ghi CSV 27 cột bằng `csv.DictWriter`.

Trong [notebook thu thập](notebooks/crawl.ipynb), đặt `RUN_ID` và `COLLECT = True` để thu đợt mới. Để xuất lại từ CSV danh sách và checkpoint đã có, đặt `COLLECT = False` và `EXPORT_RAW = True`.

## Chạy phân tích

Từ thư mục gốc repo, tạo môi trường Python 3.11 và cài thư viện:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Chọn kernel `.venv` trong VS Code. Mỗi notebook có cell **Đường dẫn tệp** để chọn dữ liệu.

| Notebook | Công việc |
| --- | --- |
| [EDA](notebooks/eda.ipynb) | Chuẩn hóa dữ liệu, phân tích phân bố và giá rao theo nhóm xe, xuất bảng tổng hợp. |
| [Preprocess](notebooks/preprocess.ipynb) | Giữ xe cũ đang rao có giá hợp lệ, chia theo nhóm tin và điền dữ liệu thiếu từ tập train. |
| [Modeling](notebooks/modeling.ipynb) | So sánh mô hình dự đoán giá rao, ước lượng khoảng Q25–Q75 và giải thích CatBoost bằng SHAP. |

Trình tự đầy đủ là **EDA → Preprocess → Modeling**. Sau khi clone, EDA tự đọc `bonbanh_eda_clean.csv` có sẵn. Bản sạch đã bỏ nội dung mô tả và giữ năm nhóm đặc trưng trích xuất. Có thể chạy thẳng Modeling với cặp CSV và schema đã tiền xử lý. [Danh mục dữ liệu](data/bonbanh/README.md) · [Gán nhãn mô tả](#gán-nhãn-mô-tả)

## Kết quả dự đoán giá rao

| Mô hình | MAE validation | MAE test |
| --- | ---: | ---: |
| Random Forest | 67,10 | 77,95 |
| XGBoost theo cấu hình Chợ Tốt | 64,44 | 77,25 |
| XGBoost tối ưu Bonbanh | **56,08** | **71,40** |

MAE tính theo triệu đồng. Ba cấu hình dùng cùng bộ chia theo nhóm tin của Bonbanh. Mô hình được chọn theo MAE trên validation.

## Gán nhãn mô tả

Nếu có CSV raw cục bộ, có thể xem tiến độ gán nhãn và chạy bước trích xuất Gemini. Đặt \`GEMINI_API_KEY\` trong tệp \`.env\` cục bộ trước khi gọi Gemini.

\`\`\`powershell
.\.venv\Scripts\python.exe -X utf8 src/bonbanh/show_extraction_progress.py --once
.\.venv\Scripts\python.exe -X utf8 -u src/bonbanh/evaluate_description_api.py
.\.venv\Scripts\python.exe -X utf8 -u src/bonbanh/extract_descriptions_api.py
\`\`\`

Sau khi gán nhãn, chạy lại EDA để xuất bản sạch. [Mã nguồn thu thập và xử lý](src/bonbanh/)
