# Phân tích giá ô tô trên Bonbanh

Đồ án DS111 phân tích giá rao ô tô trên [Bonbanh](https://bonbanh.com/oto). Bộ dữ liệu ngày 07/12/2026 có 27.899 tin. Tập huấn luyện và đánh giá gồm 22.434 tin xe cũ có giá rao hợp lệ, đang rao hoặc đã bán.

## Chạy thử bằng Docker

Mở Docker Desktop rồi chạy lệnh sau từ thư mục gốc của dự án.

```powershell
docker compose up -d --build --wait
```

Bản Docker có sẵn dữ liệu mẫu và mô hình XGBoost. Tổng giá trị xe đã bán được tính theo giá rao. Xem [hướng dẫn chạy Docker](deploy/README.md) để cấu hình và vận hành.

![Ảnh chụp trang Tổng quan của Bonbanh Analytics](deploy/overview.jpg)

*Ảnh minh họa chụp sau khi chốt dữ liệu cho EDA. Trang Tổng quan trong ảnh đã có dữ liệu cập nhật. Phân tích khám phá dữ liệu (EDA) dùng bộ 27.899 tin ngày 07/12/2026.*

## Thu thập dữ liệu

```mermaid
flowchart LR
    A["Tải danh sách tin"] --> B["Đọc chi tiết từng tin"]
    B --> C["Ghép theo mã tin và URL"]
    C --> D["Xuất CSV 27 cột"]
```

[`collect_all.py`](src/bonbanh/collect_all.py) tải danh sách tin bằng `urllib.request` và đọc trang bằng BeautifulSoup. [`collect_details.py`](src/bonbanh/collect_details.py) kiểm tra mã tin rồi đọc giá, thông số và mô tả xe. [`export_eda_raw.py`](src/bonbanh/export_eda_raw.py) ghép dữ liệu theo mã tin và URL, sau đó xuất CSV 27 cột với mỗi tin trên một dòng.

[![Trang tin rao Bonbanh với bộ lọc xe và một tin mẫu](assets/bonbanh-listings.png)](https://bonbanh.com/oto)

*Ảnh đã ẩn thông tin liên hệ.*

Để thu thập đợt mới, đặt `RUN_ID` và `COLLECT = True` trong [`crawl.ipynb`](notebooks/crawl.ipynb). Để xuất lại từ danh sách và tiến độ đã lưu, đặt `COLLECT = False` và `EXPORT_RAW = True`.

## Chạy notebook

Chạy các lệnh sau trong PowerShell tại thư mục gốc để cài môi trường Python 3.14.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Chọn môi trường `.venv` rồi chạy từ thư mục gốc hoặc `notebooks/`. CSV thô của đợt 07/12 nằm tại `data/bonbanh/bonbanh_raw.csv`. Chạy lần lượt [Thu thập](notebooks/crawl.ipynb), [Tiền xử lý](notebooks/preprocess.ipynb), [Phân tích khám phá](notebooks/eda.ipynb) và [Huấn luyện mô hình](notebooks/modeling.ipynb). Notebook thu thập mặc định đọc dữ liệu đã lưu. Có thể chạy riêng notebook huấn luyện với CSV và tệp cấu hình trong `data/bonbanh/`.

Bộ dữ liệu huấn luyện giữ năm thuộc tính trích từ mô tả người bán. CSV thô trên GitHub dùng mã nhóm thay cho mô tả gốc để tái lập EDA và cách chia tập. Dùng bản nội bộ có mô tả gốc khi cần gán nhãn lại. [Tệp dữ liệu](data/bonbanh/README.md) · [Từ điển dữ liệu](docs/bonbanh_data_dictionary.md) · [Gán nhãn mô tả](#gán-nhãn-mô-tả)

## Power BI

Mở [Bonbanh.pbip](power-bi/Bonbanh.pbip) bằng Power BI Desktop và chọn **Refresh** để nạp dữ liệu đã nhúng. Hai ảnh dưới đây dùng bộ dữ liệu ngày 07/12/2026, cùng mốc với EDA.

### Tổng quan thị trường

![Power BI hiển thị số tin rao, tin đã bán và phân bố giá](assets/powerbi-overview.jpg)

### Định giá tham khảo

![Power BI so sánh giá rao của 19 tin Ford Ranger tương đồng](assets/powerbi-price-guide.jpg)

## Kết quả mô hình

XGBoost có thêm dung tích động cơ đạt sai số tuyệt đối trung bình (MAE) thấp nhất trên tập xác thực. Trên tập kiểm thử, MAE của mô hình thấp hơn khoảng 32% so với mốc trung vị theo nhóm.

| Mô hình | MAE xác thực (triệu đồng) | MAE kiểm thử (triệu đồng) |
| --- | ---: | ---: |
| XGBoost điều chỉnh + dung tích | **67,00** | **70,73** |
| XGBoost điều chỉnh Bonbanh | 69,54 | 71,11 |
| XGBoost theo cấu hình Chợ Tốt | 76,41 | 75,10 |
| Random Forest | 89,22 | 89,84 |
| XGBoost mặc định | 106,75 | 106,32 |
| CatBoost cơ bản | 105,33 | 114,42 |
| CatBoost thêm mô tả | 109,78 | 114,48 |
| Trung vị theo nhóm | 120,11 | 104,51 |
| Ridge | 134,50 | 127,54 |

Bảng lấy số từ đầu ra `notebooks/modeling.ipynb` trong bản làm việc. [Notebook trên GitHub](notebooks/modeling.ipynb) lưu kết quả của một lần chạy khác.

## Gán nhãn mô tả

Gemini trả nhãn “Không đề cập” theo cấu hình. Khi lưu CSV thô, nhãn này và nhãn cũ `not_mention` được ghi thành ô trống. Bước phân tích giữ giá trị thiếu, còn bước tiền xử lý điền nhãn `missing`. Trạng thái trích xuất vẫn ghi nhận tiến độ khi cả năm ô đều trống.

Notebook thu thập đọc trạng thái trích xuất từ CSV thô. Trong 27.899 tin, 16.113 có trạng thái “Đã đọc”, 11.754 “Đã trích xuất bằng API” và 32 “Thiếu mô tả”. Độ chính xác của quá trình trích xuất năm thuộc tính từ mô tả chưa được kiểm chứng độc lập.

Các lệnh gán nhãn mặc định đọc `data/bonbanh/bonbanh_raw.csv`. Đặt `GEMINI_API_KEY` trong `.env` trước khi gọi Gemini.

```powershell
.\.venv\Scripts\python.exe -X utf8 src/bonbanh/show_extraction_progress.py --once
.\.venv\Scripts\python.exe -X utf8 -u src/bonbanh/evaluate_description_api.py
.\.venv\Scripts\python.exe -X utf8 -u src/bonbanh/extract_descriptions_api.py
```

Dùng [notebook phân tích ban đầu](https://github.com/nguyenanfms/bonbanh-car-price-analysis/blob/578f466f0c703cdaa4eedff09b875e646d94b2b3/notebooks/eda.ipynb) để tạo lại CSV sạch từ dữ liệu thô. [Mã thu thập và xử lý](src/bonbanh/)
